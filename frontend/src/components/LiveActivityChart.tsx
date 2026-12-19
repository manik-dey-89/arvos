'use client'
import { useState, useEffect, useRef } from 'react'

export function LiveActivityChart() {
  const [points, setPoints] = useState<number[]>(() =>
    Array.from({ length: 20 }, () => Math.random() * 60 + 20)
  )
  const [animKey, setAnimKey] = useState(0)
  const intervalRef = useRef<ReturnType<typeof setInterval>>()

  useEffect(() => {
    intervalRef.current = setInterval(() => {
      setPoints(prev => [...prev.slice(1), Math.random() * 60 + 20])
      setAnimKey(k => k + 1)
    }, 3000)
    return () => clearInterval(intervalRef.current)
  }, [])

  const W = 400
  const H = 100
  const pad = 10

  const xs = points.map((_, i) => pad + (i / (points.length - 1)) * (W - pad * 2))
  const ys = points.map(v => H - pad - (v / 100) * (H - pad * 2))

  const pathD = xs.map((x, i) => `${i === 0 ? 'M' : 'L'} ${x.toFixed(1)} ${ys[i].toFixed(1)}`).join(' ')
  const areaD = `${pathD} L ${xs[xs.length - 1].toFixed(1)} ${H} L ${xs[0].toFixed(1)} ${H} Z`

  return (
    <div className="glass-card-animated p-4 rounded-2xl">
      <style>{`
        .chart-line-draw {
          stroke-dasharray: 1200;
          stroke-dashoffset: 1200;
          animation: chart-draw 1s ease forwards;
        }
        @keyframes chart-draw { to { stroke-dashoffset: 0; } }
        @keyframes dot-pulse {
          0%, 100% { opacity: 0.6; r: 2; }
          50% { opacity: 1; r: 3; }
        }
        .chart-dot { animation: dot-pulse 2s ease-in-out infinite; }
      `}</style>
      <div className="flex items-center justify-between mb-3">
        <span className="text-xs font-semibold text-cyan-400 uppercase tracking-widest">System Activity</span>
        <span className="flex items-center gap-1.5 text-xs">
          <span
            className="inline-block w-1.5 h-1.5 rounded-full bg-cyan-400"
            style={{ animation: 'neon-pulse 1.5s ease-in-out infinite' }}
          />
          <span className="text-cyan-400/70">LIVE</span>
        </span>
      </div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full"
        style={{ height: 80, overflow: 'visible' }}
        preserveAspectRatio="none"
      >
        <defs>
          <linearGradient id="chart-area-grad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#06b6d4" stopOpacity="0.3" />
            <stop offset="100%" stopColor="#06b6d4" stopOpacity="0" />
          </linearGradient>
          <linearGradient id="chart-line-grad" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#06b6d4" />
            <stop offset="100%" stopColor="#8b5cf6" />
          </linearGradient>
          <filter id="chart-glow-filter">
            <feGaussianBlur stdDeviation="2" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* Grid lines */}
        {[25, 50, 75].map(y => {
          const lineY = H - pad - (y / 100) * (H - pad * 2)
          return (
            <line
              key={y}
              x1={pad}
              x2={W - pad}
              y1={lineY}
              y2={lineY}
              stroke="rgba(6,182,212,0.08)"
              strokeWidth="1"
            />
          )
        })}

        {/* Area fill */}
        <path d={areaD} fill="url(#chart-area-grad)" />

        {/* Animated line */}
        <path
          key={animKey}
          d={pathD}
          fill="none"
          stroke="url(#chart-line-grad)"
          strokeWidth="1.5"
          strokeLinecap="round"
          filter="url(#chart-glow-filter)"
          className="chart-line-draw"
        />

        {/* Glowing data points */}
        {xs.map((x, i) => (
          <circle
            key={i}
            cx={x}
            cy={ys[i]}
            r="2"
            fill="#06b6d4"
            filter="url(#chart-glow-filter)"
            className="chart-dot"
            style={{ animationDelay: `${(i % 5) * 0.3}s` }}
          />
        ))}
      </svg>
    </div>
  )
}
