
import { useState, useRef, useEffect, useCallback } from 'react'
import { motion } from 'framer-motion'
import { toast } from 'react-hot-toast'
import { useAuth } from '@/contexts/AuthContext'
import {
  XMarkIcon,
  EnvelopeIcon,
  LockClosedIcon,
  UserIcon,
  FaceSmileIcon,
  ArrowPathIcon,
  CheckCircleIcon,
  ExclamationCircleIcon,
  ShieldCheckIcon,
  EyeIcon,
  EyeSlashIcon
} from '@heroicons/react/24/outline'
import { ArvosLogo } from '@/components/ArvosLogo'

const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5000'

type Mode = 'login' | 'signup' | 'face-login' | 'face-register' | 'face-enroll'

// ────────────────────────────────────────────────────────────────────────────
// Module-level face-api model management (shared across modal mounts)
// ────────────────────────────────────────────────────────────────────────────

const MODEL_URL = '/face-models'
const MODEL_LOAD_TIMEOUT_MS = 30000

let cachedFaceApi: any = null
let modelLoadPromise: Promise<any> | null = null

function withTimeout<T>(p: Promise<T>, ms: number, label: string): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`${label} timed out after ${ms / 1000}s`)), ms)
    p.then(v => { clearTimeout(timer); resolve(v) }).catch(e => { clearTimeout(timer); reject(e) })
  })
}

function loadScript(src: string): Promise<void> {
  return new Promise((resolve, reject) => {
    if (document.querySelector(`script[src="${src}"]`)) { resolve(); return }
    const s = document.createElement('script')
    s.src = src
    s.async = true
    s.onload = () => resolve()
    s.onerror = () => reject(new Error(`Failed to fetch ${src}`))
    document.head.appendChild(s)
  })
}

/**
 * Loads the face-api UMD build and the three model nets exactly once per
 * page session. Every component mount reuses the same promise, so the model
 * weights are fetched from the browser cache rather than re-downloaded.
 *
 * The UMD build is loaded via a plain <script> tag on purpose: bundling it
 * through webpack makes face-api's environment detection pick the Node.js
 * path, breaking its internal fetch used by loadFromUri().
 */
function getFaceApi(): Promise<any> {
  if (cachedFaceApi) return Promise.resolve(cachedFaceApi)
  if (modelLoadPromise) return modelLoadPromise

  modelLoadPromise = (async () => {
    await withTimeout(loadScript('/face-api.min.js'), 20000, 'face-api script')
    const faceapi = (window as any).faceapi
    if (!faceapi) throw new Error('faceapi global missing after script load')

    const stages: Array<[string, () => Promise<any>]> = [
      ['face detector', () => faceapi.nets.tinyFaceDetector.loadFromUri(MODEL_URL)],
      ['landmark model', () => faceapi.nets.faceLandmark68Net.loadFromUri(MODEL_URL)],
      ['recognition model', () => faceapi.nets.faceRecognitionNet.loadFromUri(MODEL_URL)],
    ]
    for (const [name, load] of stages) {
      try {
        await withTimeout(load(), MODEL_LOAD_TIMEOUT_MS, name)
      } catch (err: any) {
        throw new Error(`${name}: ${err?.message || String(err)}`)
      }
    }
    cachedFaceApi = faceapi
    return faceapi
  })()

  // On failure drop the promise so a retry can start clean.
  modelLoadPromise = modelLoadPromise.catch(err => { modelLoadPromise = null; throw err })
  return modelLoadPromise
}

// ────────────────────────────────────────────────────────────────────────────
// Liveness metrics from 68-point landmarks (dlib numbering)
// ────────────────────────────────────────────────────────────────────────────

const dist = (a: { x: number; y: number }, b: { x: number; y: number }) =>
  Math.hypot(a.x - b.x, a.y - b.y)

export interface LivenessMetrics {
  ear: number            // mean eye aspect ratio (both eyes)
  yaw: number            // nose offset from eye midpoint / inter-eye distance
  mouthOpen: number      // inner-lip gap / mouth width
}

function computeMetrics(pts: Array<{ x: number; y: number }>): LivenessMetrics {
  // Eyes: left 36-41, right 42-47
  const earLeft  = (dist(pts[37], pts[41]) + dist(pts[38], pts[40])) / (2 * dist(pts[36], pts[39]))
  const earRight = (dist(pts[43], pts[47]) + dist(pts[44], pts[46])) / (2 * dist(pts[42], pts[45]))
  const ear = (earLeft + earRight) / 2

  const interEye = dist(pts[36], pts[45]) || 1
  const eyeMid = { x: (pts[36].x + pts[45].x) / 2, y: (pts[36].y + pts[45].y) / 2 }
  const yaw = (pts[30].x - eyeMid.x) / interEye

  const mouthWidth = dist(pts[48], pts[54]) || 1
  const mouthOpen = dist(pts[62], pts[66]) / mouthWidth

  return { ear, yaw, mouthOpen }
}

type LivenessChallengeKey = 'blink' | 'turn' | 'mouth'

interface LivenessChallenge {
  key: LivenessChallengeKey
  label: string
  check: (current: LivenessMetrics, baseline: LivenessMetrics, phase: 'active' | 'recovered') => boolean
}

// Each challenge = a change from baseline, then a return toward it.
const CHALLENGES: Record<LivenessChallengeKey, LivenessChallenge> = {
  blink: {
    key: 'blink',
    label: 'Blink your eyes clearly',
    check: (cur, base, phase) =>
      phase === 'active'
        ? cur.ear < Math.min(0.7 * base.ear, 0.19)          // eyes closed vs baseline
        : cur.ear > 0.85 * base.ear,                        // eyes open again
  },
  turn: {
    key: 'turn',
    label: 'Slowly turn your head to one side, then back',
    check: (cur, base, phase) =>
      phase === 'active'
        ? Math.abs(cur.yaw - base.yaw) > 0.07               // head rotated
        : Math.abs(cur.yaw - base.yaw) < 0.04,              // back to centre
  },
  mouth: {
    key: 'mouth',
    label: 'Open your mouth wide, then close it',
    check: (cur, base, phase) =>
      phase === 'active'
        ? cur.mouthOpen > base.mouthOpen + 0.12
        : cur.mouthOpen < base.mouthOpen + 0.05,
  },
}

const LIVENESS_TIMEOUT_MS = 20000

// ────────────────────────────────────────────────────────────────────────────
// Component
// ────────────────────────────────────────────────────────────────────────────

export function AuthModal({ isOpen, onClose, initialMode = 'login' }: {
  isOpen: boolean
  onClose: () => void
  initialMode?: Mode
}) {
  const { login, signup, loginWithGoogle, loginWithFace, registerFace, user, token } = useAuth()
  const [mode, setMode] = useState<Mode>(initialMode)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [showPw, setShowPw] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  // Face capture state
  const [faceModelsLoaded, setFaceModelsLoaded] = useState(false)
  const [modelStage, setModelStage] = useState('')
  const [faceDetected, setFaceDetected] = useState(false)
  const [faceDescriptor, setFaceDescriptor] = useState<number[] | null>(null)
  const [biometricConsent, setBiometricConsent] = useState(false)
  const [livenessPhase, setLivenessPhase] = useState<'idle' | 'verifying' | 'passed'>('idle')
  const [livenessQueue, setLivenessQueue] = useState<LivenessChallengeKey[]>([])
  const [livenessIndex, setLivenessIndex] = useState(0)
  const [livenessStage, setLivenessStage] = useState<'active' | 'recovered' | 'done'>('active')
  const [liveMetrics, setLiveMetrics] = useState<LivenessMetrics | null>(null)
  const videoRef = useRef<HTMLVideoElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const faceapiRef = useRef<any>(null)
  const detectionLoopRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const cameraStartingRef = useRef(false)

  // Liveness bookkeeping (refs — read inside the detection interval)
  const baselineRef = useRef<LivenessMetrics | null>(null)
  const challengePhaseRef = useRef<'active' | 'recovered'>('active')
  const challengeDoneRef = useRef<(ok: boolean) => void>(() => {})
  const metricsHistoryRef = useRef<LivenessMetrics[]>([])

  useEffect(() => {
    if (isOpen) {
      setMode(initialMode)
      setError('')
    }
  }, [isOpen, initialMode])

  // Kick off model loading as soon as a face mode opens, so weights are
  // warm before the camera even starts. Progress text prevents the
  // "Loading face models…" state from looking stuck.
  useEffect(() => {
    if (!isOpen) return
    if (mode !== 'face-login' && mode !== 'face-register' && mode !== 'face-enroll') return
    let cancelled = false
    setModelStage('Loading face recognition engine…')
    getFaceApi()
      .then(faceapi => {
        if (cancelled) return
        faceapiRef.current = faceapi
        setFaceModelsLoaded(true)
        setModelStage('')
      })
      .catch(err => {
        if (cancelled) return
        const detail = err?.message || String(err)
        console.error('face-api load error:', detail)
        setModelStage('')
        setError(`Could not load face models (${detail}). Check your connection and retry.`)
      })
    return () => { cancelled = true }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, mode])

  const resetLiveness = useCallback(() => {
    baselineRef.current = null
    metricsHistoryRef.current = []
    challengePhaseRef.current = 'active'
    setLivenessPhase('idle')
    setLivenessQueue([])
    setLivenessIndex(0)
    setLivenessStage('active')
  }, [])

  // ── Camera ────────────────────────────────────────────────────────────────

  const stopCamera = useCallback(() => {
    if (detectionLoopRef.current) { clearInterval(detectionLoopRef.current); detectionLoopRef.current = null }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(t => t.stop())
      streamRef.current = null
    }
    setFaceDetected(false)
    setFaceDescriptor(null)
    resetLiveness()
  }, [resetLiveness])

  // Auto-start camera whenever a face mode becomes active
  useEffect(() => {
    if (isOpen && (mode === 'face-login' || mode === 'face-register' || mode === 'face-enroll')) {
      const timer = setTimeout(() => { startCamera() }, 100)
      return () => clearTimeout(timer)
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, mode])

  const startCamera = useCallback(async () => {
    if (cameraStartingRef.current || streamRef.current) return
    cameraStartingRef.current = true
    try {
      setModelStage('Starting face models…')
      const faceapi = await getFaceApi()
      faceapiRef.current = faceapi
      setFaceModelsLoaded(true)
      setModelStage('')

      // Get permission with facingMode:'user' so Chrome auto-picks the
      // built-in front camera without the phone/virtual device picker.
      const permStream = await withTimeout(
        navigator.mediaDevices.getUserMedia({
          video: { facingMode: 'user', width: { ideal: 320 }, height: { ideal: 240 } }
        }),
        15000, 'camera permission'
      )
      permStream.getTracks().forEach(t => t.stop())

      // Pick the best local webcam, skipping virtual/phone devices.
      let deviceId: string | undefined
      try {
        const devices = await navigator.mediaDevices.enumerateDevices()
        const videoDevices = devices.filter(d => d.kind === 'videoinput')
        const VIRTUAL_PATTERNS = [
          'phone', 'android', 'ios', 'iphone', 'ipad', 'realme', 'samsung',
          'xiaomi', 'oppo', 'vivo', 'oneplus', 'bluetooth', 'remote', 'hub',
          'virtual', 'obs', 'snap camera', 'droidcam', 'iriun', 'camo',
        ]
        const localDevices = videoDevices.filter(d => {
          const label = d.label.toLowerCase()
          return !VIRTUAL_PATTERNS.some(p => label.includes(p))
        })
        const pool = localDevices.length > 0 ? localDevices : videoDevices
        const BUILTIN_PATTERNS = ['integrated', 'built-in', 'facetime', 'hd camera', 'internal', 'laptop', 'webcam']
        const builtIn = pool.find(d => {
          const label = d.label.toLowerCase()
          return BUILTIN_PATTERNS.some(p => label.includes(p))
        })
        deviceId = (builtIn ?? pool[0])?.deviceId
      } catch { /* enumeration failed — facingMode fallback below */ }

      const constraints: MediaStreamConstraints = {
        video: deviceId
          ? { deviceId: { exact: deviceId }, width: { ideal: 320 }, height: { ideal: 240 } }
          : { facingMode: 'user', width: { ideal: 320 }, height: { ideal: 240 } }
      }
      const stream = await withTimeout(
        navigator.mediaDevices.getUserMedia(constraints),
        15000, 'camera start'
      )
      streamRef.current = stream
      if (videoRef.current) {
        videoRef.current.srcObject = stream
        await withTimeout(videoRef.current.play(), 10000, 'video playback')
      }

      // Detection + metric loop at 250 ms — feeds the face badge, the live
      // liveness metrics, and the baseline snapshot.
      if (detectionLoopRef.current) clearInterval(detectionLoopRef.current)
      detectionLoopRef.current = setInterval(() => runDetectionTick(), 250)
    } catch (err: any) {
      console.error('Camera start error:', err)
      setError(`Camera unavailable: ${err?.message || 'permission denied'}. Allow camera access and retry.`)
    } finally {
      cameraStartingRef.current = false
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // One frame of detection + liveness metric extraction.
  const runDetectionTick = useCallback(async () => {
    const faceapi = faceapiRef.current
    if (!faceapi || !videoRef.current || !streamRef.current) return
    if (!faceapi.nets.tinyFaceDetector.isLoaded || !faceapi.nets.faceLandmark68Net.isLoaded) return
    try {
      const detection = await faceapi
        .detectSingleFace(videoRef.current, new faceapi.TinyFaceDetectorOptions({ inputSize: 416, scoreThreshold: 0.4 }))
        .withFaceLandmarks()

      if (!detection) {
        setFaceDetected(false)
        setLiveMetrics(null)
        return
      }
      setFaceDetected(true)

      const metrics = computeMetrics(detection.landmarks.positions)
      setLiveMetrics(metrics)
      metricsHistoryRef.current.push(metrics)
      if (metricsHistoryRef.current.length > 40) metricsHistoryRef.current.shift()

      // Baseline: average of the first stable window once a face is seen.
      if (!baselineRef.current && metricsHistoryRef.current.length >= 8) {
        const h = metricsHistoryRef.current.slice(0, 8)
        baselineRef.current = {
          ear: h.reduce((s, m) => s + m.ear, 0) / h.length,
          yaw: h.reduce((s, m) => s + m.yaw, 0) / h.length,
          mouthOpen: h.reduce((s, m) => s + m.mouthOpen, 0) / h.length,
        }
        console.log('[face-auth] liveness baseline established:', JSON.stringify(baselineRef.current))
      }
    } catch { /* transient frame errors are ignored */ }
  }, [])

  // ── Liveness ───────────────────────────────────────────────────────────────

  const runLiveness = useCallback(async (keys: LivenessChallengeKey[]): Promise<boolean> => {
    if (!baselineRef.current) {
      // Need a few seconds of a stable face first.
      await new Promise<void>(resolve => {
        let waited = 0
        const w = setInterval(() => {
          if (baselineRef.current || waited >= 6000) { clearInterval(w); resolve() }
          waited += 300
        }, 300)
      })
    }
    if (!baselineRef.current) {
      setError('No stable face detected. Center your face in the camera and try again.')
      return false
    }

    setLivenessQueue(keys)
    setLivenessIndex(0)

    for (let i = 0; i < keys.length; i++) {
      setLivenessIndex(i)
      setLivenessStage('active')
      challengePhaseRef.current = 'active'
      const challenge = CHALLENGES[keys[i]]
      const ok = await new Promise<boolean>(resolve => {
        const deadline = setTimeout(() => resolve(false), LIVENESS_TIMEOUT_MS)
        challengeDoneRef.current = (okFlag: boolean) => {
          clearTimeout(deadline)
          resolve(okFlag)
        }
      })
      challengeDoneRef.current = () => {}
      if (!ok) {
        setLivenessQueue([])
        setLivenessPhase('idle')
        setError(`Liveness could not be verified ("${challenge.label.toLowerCase()}"). Retry in good lighting.`)
        return false
      }
    }
    setLivenessIndex(keys.length)
    setLivenessStage('done')
    setLivenessPhase('passed')
    return true
  }, [])

  // Watch metrics and resolve the in-flight challenge when the user performs it.
  useEffect(() => {
    if (liveMetrics && baselineRef.current && livenessQueue.length > 0) {
      const current = livenessQueue[livenessIndex]
      if (!current) return
      const challenge = CHALLENGES[current]
      const base = baselineRef.current
      const phase = challengePhaseRef.current
      if (challenge.check(liveMetrics, base, phase)) {
        if (phase === 'active') {
          console.log(`[face-auth] liveness challenge "${current}" triggered, awaiting recovery`)
          challengePhaseRef.current = 'recovered'
          setLivenessStage('recovered')
        } else {
          console.log(`[face-auth] liveness challenge "${current}" recovered → PASSED`)
          challengePhaseRef.current = 'active'
          setLivenessStage('active')
          challengeDoneRef.current(true)
          if (livenessIndex + 1 < livenessQueue.length) setLivenessIndex(i => i + 1)
        }
      }
    }
  }, [liveMetrics, livenessPhase, livenessQueue, livenessIndex, livenessStage])

  // ── Descriptor capture (averaged over several frames) ────────────────────

  const captureDescriptor = useCallback(async (purpose: 'register' | 'login'): Promise<number[] | null> => {
    const faceapi = faceapiRef.current
    if (!faceapi || !videoRef.current) return null
    if (!faceapi.nets.tinyFaceDetector.isLoaded || !faceapi.nets.faceLandmark68Net.isLoaded || !faceapi.nets.faceRecognitionNet.isLoaded) {
      console.error('[face-auth] capture aborted: nets not all loaded',
        faceapi.nets.tinyFaceDetector.isLoaded, faceapi.nets.faceLandmark68Net.isLoaded, faceapi.nets.faceRecognitionNet.isLoaded)
      return null
    }

    // Collect up to 10 frames with per-frame quality gates. The recognition
    // net is the same instance used at registration and login, so the
    // embedding model and preprocessing are identical on both paths.
    type Frame = { descriptor: Float64Array; score: number; boxW: number; boxH: number }
    const frames: Frame[] = []
    for (let attempt = 0; attempt < 10 && frames.length < 7; attempt++) {
      if (attempt > 0) await new Promise(r => setTimeout(r, 180))
      try {
        const det = await faceapi
          .detectSingleFace(videoRef.current, new faceapi.TinyFaceDetectorOptions({ inputSize: 416, scoreThreshold: 0.3 }))
          .withFaceLandmarks()
          .withFaceDescriptor()
        if (!det) continue
        const box = det.detection.box
        const f: Frame = {
          descriptor: Float64Array.from(det.descriptor),
          score: det.detection.score,
          boxW: box.width,
          boxH: box.height,
        }
        // Quality gate: confident detection, face large enough to align
        // landmarks reliably (>= 90 px wide at 320x240 capture size).
        if (f.score < 0.45) { console.log('[face-auth] frame skipped: low score', f.score.toFixed(3)); continue }
        if (f.boxW < 90 || f.boxH < 90) { console.log('[face-auth] frame skipped: small box', f.boxW.toFixed(0), f.boxH.toFixed(0)); continue }
        frames.push(f)
      } catch (err) { console.warn('[face-auth] frame error:', err) }
    }

    console.log(`[face-auth] capture (${purpose}): ${frames.length} quality frames,`,
      'scores:', frames.map(f => f.score.toFixed(2)).join(','),
      'boxes:', frames.map(f => `${f.boxW.toFixed(0)}x${f.boxH.toFixed(0)}`).join(','))

    if (frames.length < 2) {
      console.error('[face-auth] capture failed: fewer than 2 quality frames')
      return null
    }

    // Medoid clustering: pick the frame closest to all others, then keep
    // frames within 0.35 of it. Unlike a fixed 0.12 pairwise cutoff (which
    // real webcam variance exceeds), this discards genuine outliers
    // (partial faces, blur) while keeping same-person frames together.
    const dist2 = (a: Float64Array, b: Float64Array) => {
      let sq = 0
      for (let i = 0; i < 128; i++) sq += (a[i] - b[i]) ** 2
      return Math.sqrt(sq)
    }
    const n = frames.length
    const pairwise: number[][] = Array.from({ length: n }, () => Array(n).fill(0))
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      const d = dist2(frames[i].descriptor, frames[j].descriptor)
      pairwise[i][j] = pairwise[j][i] = d
    }
    let medoid = 0
    let bestTotal = Infinity
    for (let i = 0; i < n; i++) {
      const total = pairwise[i].reduce((s, v) => s + v, 0)
      if (total < bestTotal) { bestTotal = total; medoid = i }
    }
    const CLUSTER_R = 0.35
    const cluster = frames.filter((_, idx) => idx === medoid || pairwise[medoid][idx] <= CLUSTER_R)
    console.log('[face-auth] frame distances from medoid:', pairwise[medoid].map(d => d.toFixed(3)).join(','),
      `→ kept ${cluster.length}/${n}`)
    if (cluster.length < 2) {
      console.error('[face-auth] capture failed: no stable frame cluster (face likely moving or occluded)')
      return null
    }

    const avg = new Array(128).fill(0)
    for (const f of cluster) for (let i = 0; i < 128; i++) avg[i] += f.descriptor[i] / cluster.length
    const descriptor = avg.map(v => +v.toFixed(6))
    let norm = 0
    for (const v of descriptor) norm += v * v
    console.log(`[face-auth] ${purpose} template: ${cluster.length}-frame average, L2 norm ${Math.sqrt(norm).toFixed(3)}`)

    setFaceDescriptor(descriptor)
    return descriptor
  }, [])

  // ── Handlers ──────────────────────────────────────────────────────────────

  const handleEmailSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')

    if (mode === 'signup' && password.length < 8) {
      setError('Password must be at least 8 characters')
      return
    }

    setLoading(true)
    try {
      let result
      if (mode === 'login') {
        result = await login(email, password)
      } else {
        result = await signup(name, email, password)
      }
      if (result.ok) {
        toast.success(mode === 'login' ? 'Welcome back!' : 'Account created!')
        onClose()
      } else {
        setError(result.error || 'Authentication failed')
      }
    } catch {
      setError('Network error')
    } finally {
      setLoading(false)
    }
  }

  const handleGoogleLogin = async () => {
    const googleClientId = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID
    if (!googleClientId || googleClientId === 'YOUR_GOOGLE_CLIENT_ID_HERE.apps.googleusercontent.com') {
      setError('Google Sign-In is not configured. Set NEXT_PUBLIC_GOOGLE_CLIENT_ID in frontend/.env.local')
      return
    }

    setError('')
    setLoading(true)

    try {
      await new Promise<void>((resolve, reject) => {
        if (typeof window === 'undefined') { reject(new Error('Not in browser')); return }
        if ((window as any).google?.accounts?.id) { resolve(); return }
        const script = document.createElement('script')
        script.src = 'https://accounts.google.com/gsi/client'
        script.async = true
        script.defer = true
        script.onload = () => resolve()
        script.onerror = () => reject(new Error('Failed to load Google Sign-In'))
        document.head.appendChild(script)
      })

      const handleGoogleCredentialResponse = async (response: { credential: string }) => {
        try {
          const result = await loginWithGoogle(response.credential, '', '')
          if (result.ok) {
            toast.success('Signed in with Google!')
            onClose()
          } else {
            setError(result.error || 'Google login failed')
          }
        } catch {
          setError('Google login failed')
        } finally {
          setLoading(false)
        }
      }

      const googleAccounts = (window as any).google?.accounts?.id
      if (!googleAccounts) {
        setError('Google Sign-In failed to load. Please refresh and try again.')
        setLoading(false)
        return
      }

      googleAccounts.initialize({
        client_id: googleClientId,
        callback: handleGoogleCredentialResponse,
        auto_select: false,
        cancel_on_tap_outside: true,
      })
      googleAccounts.prompt((notification: any) => {
        if (notification.isNotDisplayed() || notification.isSkippedMoment()) {
          setError('Google sign-in is temporarily unavailable. Please try again or use email sign-in.')
          setLoading(false)
        }
      })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Google Sign-In failed')
      setLoading(false)
    }
  }

  const startFaceRegister = async () => {
    setError('')
    if (!biometricConsent) {
      setError('Please grant biometric consent to register your face.')
      return
    }
    setLoading(true)
    try {
      setLivenessPhase('verifying')
      const keys: LivenessChallengeKey[] = ['blink', 'turn', 'mouth']
        .sort(() => Math.random() - 0.5)
        .slice(0, 2) as LivenessChallengeKey[]
      const alive = await runLiveness(keys)
      if (!alive) { setLoading(false); return }

      const descriptor = await captureDescriptor('register')
      if (!descriptor) {
        setError('Could not capture a clear face template. Ensure good lighting and center your face.')
        setLoading(false)
        return
      }
      const result = await registerFace(descriptor, biometricConsent)
      console.log('[face-auth] register API:', result.ok ? 'OK' : 'FAILED', result.error || '')
      if (result.ok) {
        toast.success('Face biometric registered! You can now log in with your face.')
        stopCamera()
        onClose()
      } else {
        setError(result.error || 'Face registration failed')
      }
    } catch {
      setError('Face registration failed')
    } finally {
      setLoading(false)
    }
  }

  const startFaceLogin = async () => {
    setError('')
    setLoading(true)
    try {
      // Lightweight liveness: one random challenge before the scan.
      setLivenessPhase('verifying')
      const key: LivenessChallengeKey = (['blink', 'mouth'] as LivenessChallengeKey[])[Math.floor(Math.random() * 2)]
      const alive = await runLiveness([key])
      if (!alive) { setLoading(false); return }

      const descriptor = await captureDescriptor('login')
      if (!descriptor) {
        setError('Could not capture a clear face scan. Ensure good lighting and center your face.')
        setLoading(false)
        return
      }
      const result = await loginWithFace(descriptor)
      console.log('[face-auth] login API:', result.ok ? 'OK' : 'FAILED', result.error || '',
        result.ok ? `dist=${result.matchDistance}` : `bestDist=${result.bestDistance}`)
      if (result.ok) {
        toast.success('Face recognized! Welcome back!')
        stopCamera()
        onClose()
      } else {
        setError(result.error || 'Face not recognized')
      }
    } catch {
      setError('Face login failed')
    } finally {
      setLoading(false)
    }
  }

  const retryFaceSetup = () => {
    setError('')
    setModelStage('Reloading face models…')
    getFaceApi()
      .then(faceapi => {
        faceapiRef.current = faceapi
        setFaceModelsLoaded(true)
        setModelStage('')
        startCamera()
      })
      .catch(err => {
        setModelStage('')
        setError(`Could not load face models (${err?.message || 'unknown error'}).`)
      })
  }

  if (!isOpen) return null

  const currentChallenge = livenessQueue.length > 0 ? CHALLENGES[livenessQueue[livenessIndex]] : null

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/80 backdrop-blur-sm p-4">
      <motion.div
        initial={{ opacity: 0, scale: 0.95 }}
        animate={{ opacity: 1, scale: 1 }}
        exit={{ opacity: 0, scale: 0.95 }}
        className="glass-morphism w-full max-w-md rounded-3xl overflow-hidden shadow-2xl"
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-700/50">
          <h2 className="text-lg font-bold text-white">
            {mode === 'login' && 'Sign In to ARVOS'}
            {mode === 'signup' && 'Create Your Account'}
            {mode === 'face-login' && 'Face Recognition Login'}
            {mode === 'face-register' && 'Register Your Face'}
            {mode === 'face-enroll' && 'Add Face Biometric'}
          </h2>
          <button onClick={() => { stopCamera(); onClose() }} className="p-1.5 hover:bg-slate-700/50 rounded-lg transition-colors">
            <XMarkIcon className="w-5 h-5 text-slate-400" />
          </button>
        </div>

        <div className="p-6 space-y-4 max-h-[70vh] overflow-y-auto">
          <div className="flex justify-center mb-4">
            <ArvosLogo variant="emblem" size={72} showGlow />
          </div>
          {error && (
            <div className="flex items-center gap-2 px-4 py-2.5 bg-red-600/15 border border-red-500/30 rounded-xl text-red-400 text-sm">
              <ExclamationCircleIcon className="w-4 h-4 flex-shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* ── Email/Password forms ─────────────────────────── */}
          {(mode === 'login' || mode === 'signup') && (
            <>
              {mode === 'signup' && (
                <div>
                  <label className="text-xs text-slate-400 mb-1 block">Full Name</label>
                  <div className="relative">
                    <UserIcon className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" />
                    <input value={name} onChange={e => setName(e.target.value)} placeholder="Your name"
                      className="w-full pl-10 pr-4 py-2.5 bg-slate-800/60 border border-slate-700/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    />
                  </div>
                </div>
              )}
              <div>
                <label className="text-xs text-slate-400 mb-1 block">Email</label>
                <div className="relative">
                  <EnvelopeIcon className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" />
                  <input type="email" value={email} onChange={e => setEmail(e.target.value)} placeholder="you@example.com"
                    className="w-full pl-10 pr-4 py-2.5 bg-slate-800/60 border border-slate-700/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>
              </div>
              <div>
                <label className="text-xs text-slate-400 mb-1 block">Password</label>
                <div className="relative">
                  <LockClosedIcon className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" />
                  <input type={showPw ? 'text' : 'password'} value={password} onChange={e => setPassword(e.target.value)} placeholder="••••••••"
                    className="w-full pl-10 pr-10 py-2.5 bg-slate-800/60 border border-slate-700/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                  <button onClick={() => setShowPw(v => !v)} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300">
                    {showPw ? <EyeSlashIcon className="w-4 h-4" /> : <EyeIcon className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <button onClick={handleEmailSubmit} disabled={loading}
                className="w-full py-2.5 bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-500 hover:to-purple-500 rounded-xl text-white font-semibold text-sm transition-all disabled:opacity-60 flex items-center justify-center gap-2"
              >
                {loading ? <ArrowPathIcon className="w-4 h-4 animate-spin" /> : null}
                {mode === 'login' ? 'Sign In' : 'Create Account'}
              </button>

              <div className="flex items-center gap-3 my-2">
                <div className="flex-1 h-px bg-slate-700/50" />
                <span className="text-xs text-slate-500">or</span>
                <div className="flex-1 h-px bg-slate-700/50" />
              </div>

              <button onClick={() => { setMode('face-login') }}
                className="w-full py-2.5 bg-slate-800/60 hover:bg-slate-700/60 border border-slate-700/50 rounded-xl text-slate-300 text-sm transition-all flex items-center justify-center gap-2"
              >
                <FaceSmileIcon className="w-4 h-4 text-indigo-400" />
                Sign in with Face Recognition
              </button>

              <button onClick={handleGoogleLogin}
                className="w-full py-2.5 bg-slate-800/60 hover:bg-slate-700/60 border border-slate-700/50 rounded-xl text-slate-300 text-sm transition-all flex items-center justify-center gap-2"
              >
                <svg className="w-4 h-4" viewBox="0 0 24 24"><path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/><path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/><path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l3.66-2.84z"/><path fill="#EA4333" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/></svg>
                Continue with Google
              </button>

              <p className="text-center text-xs text-slate-500">
                {mode === 'login' ? (
                  <>Don&apos;t have an account? <button onClick={() => setMode('signup')} className="text-indigo-400 hover:text-indigo-300 font-medium">Sign up</button></>
                ) : (
                  <>Already have an account? <button onClick={() => setMode('login')} className="text-indigo-400 hover:text-indigo-300 font-medium">Sign in</button></>
                )}
              </p>
            </>
          )}

          {/* ── Face capture UI ─────────────────────────────────── */}
          {(mode === 'face-login' || mode === 'face-register' || mode === 'face-enroll') && (
            <div className="space-y-4">
              <div className="relative rounded-2xl overflow-hidden bg-slate-900 aspect-[4/3] mx-auto max-w-xs">
                <video ref={videoRef} className="w-full h-full object-cover" style={{ transform: 'scaleX(-1)' }} autoPlay muted playsInline />
                <canvas ref={canvasRef} className="hidden" />
                <div className={`absolute top-2 right-2 px-2 py-1 rounded-full text-[10px] font-medium ${faceDetected ? 'bg-green-500/80 text-white' : 'bg-red-500/80 text-white'}`}>
                  {faceDetected ? '● Face detected' : '○ Improve lighting'}
                </div>
                {!faceModelsLoaded && (
                  <div className="absolute inset-0 flex items-center justify-center bg-slate-900/80">
                    <div className="text-center">
                      <ArrowPathIcon className="w-6 h-6 text-purple-400 animate-spin mx-auto mb-2" />
                      <p className="text-xs text-slate-400">{modelStage || 'Loading face models…'}</p>
                      {error && (
                        <button onClick={retryFaceSetup}
                          className="mt-2 px-3 py-1.5 bg-indigo-600/40 text-indigo-200 rounded-lg text-xs hover:bg-indigo-600/60">
                          Retry
                        </button>
                      )}
                    </div>
                  </div>
                )}
              </div>

              {/* Live liveness guidance */}
              {livenessPhase === 'verifying' && currentChallenge && (
                <div className="text-center space-y-2 px-4 py-3 bg-indigo-950/40 border border-indigo-700/40 rounded-2xl">
                  <p className="text-xs text-slate-400">
                    Liveness check {livenessIndex + 1} of {livenessQueue.length} — {livenessStage === 'recovered' ? 'now return to normal' : 'perform this action'}
                  </p>
                  <p className="text-base text-indigo-300 font-medium">{currentChallenge.label}</p>
                  {liveMetrics && (
                    <p className="text-[10px] text-slate-500 font-mono">
                      eye: {liveMetrics.ear.toFixed(2)} · head: {liveMetrics.yaw.toFixed(2)} · mouth: {liveMetrics.mouthOpen.toFixed(2)}
                    </p>
                  )}
                </div>
              )}
              {livenessPhase === 'passed' && (
                <div className="flex items-center justify-center gap-2 px-4 py-3 bg-green-950/40 border border-green-700/40 rounded-2xl">
                  <CheckCircleIcon className="w-5 h-5 text-green-400" />
                  <p className="text-sm text-green-300">Liveness verified — capturing face template…</p>
                </div>
              )}
              {livenessPhase === 'idle' && faceDetected && (
                <p className="text-center text-xs text-slate-500">
                  Position your face in the frame. Liveness verification runs automatically when you start.
                </p>
              )}

              {/* Consent checkbox for registration */}
              {(mode === 'face-register' || mode === 'face-enroll') && (
                <label className="flex items-start gap-2 cursor-pointer">
                  <input type="checkbox" checked={biometricConsent} onChange={e => setBiometricConsent(e.target.checked)}
                    className="mt-0.5 w-4 h-4 accent-indigo-500"
                  />
                  <span className="text-xs text-slate-400 leading-relaxed">
                    I consent to ARVOS processing my facial biometric data for authentication purposes only.
                    My face template is encrypted and will never be shared with third parties. I can delete it at any time.
                  </span>
                </label>
              )}

              {/* Action buttons */}
              <div className="flex gap-2">
                {mode === 'face-register' || mode === 'face-enroll' ? (
                  <button onClick={startFaceRegister} disabled={loading || !biometricConsent || !faceModelsLoaded}
                    className="flex-1 py-2.5 bg-gradient-to-r from-indigo-600 to-purple-600 rounded-xl text-white font-semibold text-sm transition-all disabled:opacity-50 flex items-center justify-center gap-2"
                  >
                    {loading ? <ArrowPathIcon className="w-4 h-4 animate-spin" /> : <FaceSmileIcon className="w-4 h-4" />}
                    Verify & Register Face
                  </button>
                ) : (
                  <button onClick={startFaceLogin} disabled={loading || !faceModelsLoaded}
                    className="flex-1 py-2.5 bg-gradient-to-r from-indigo-600 to-purple-600 rounded-xl text-white font-semibold text-sm transition-all disabled:opacity-50 flex items-center justify-center gap-2"
                  >
                    {loading ? <ArrowPathIcon className="w-4 h-4 animate-spin" /> : <FaceSmileIcon className="w-4 h-4" />}
                    Verify & Login
                  </button>
                )}
                <button onClick={stopCamera}
                  className="px-4 py-2.5 bg-slate-700/50 hover:bg-slate-600/50 rounded-xl text-slate-400 text-sm transition-colors"
                >
                  Cancel
                </button>
              </div>

              {/* Back to email login */}
              <button onClick={() => { stopCamera(); setMode('login') }}
                className="w-full text-center text-xs text-slate-500 hover:text-slate-300"
              >
                ← Back to email login
              </button>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3 border-t border-slate-700/50 flex items-center justify-center gap-1.5 text-[11px] text-slate-500">
          <ShieldCheckIcon className="w-3.5 h-3.5" />
          Your data is encrypted and securely stored
        </div>
      </motion.div>
    </div>
  )
}
