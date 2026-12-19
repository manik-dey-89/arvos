'use client'

interface EnergyRingProps {
  size?: number
  color?: 'cyan' | 'violet' | 'purple'
  value?: number // 0–100
  label?: string
  sublabel?: string
  speed?: 'slow' | 'medium' | 'fast'
}

export function EnergyRing({
  size = 80,
  color = 'cyan',
  value = 75,
  label = '',
  sublabel = '',
  speed = 'medium',
}: EnergyRingProps) {
  const colorMap = {
    cyan:   { stroke: '#06b6d4', text: '#67e8f9' },
    violet: { stroke: '#8b5cf6', text: '#c4b5fd' },
    purple: { stroke: '#a855f7', text: '#d8b4fe' },
  }
  const speedMap = { slow: '12s', medium: '6s', fast: '3s' }

  const c = colorMap[color]
  const dur = speedMap[speed]

  const outerR = size / 2 - 4
  const innerR = size / 2 - 10
  const midR   = (outerR + innerR) / 2
  const circumference = 2 * Math.PI * innerR
  const dashOffset = circumference - (value / 100) * circumference

  const filterId = `glow-${color}-${size}`

  return (
    <div
      style={{
        width: size,
        height: size,
        position: 'relative',
        display: 'inline-flex',
        alignItems: 'center',
        justifyContent: 'center',
        flexShrink: 0,
      }}
    >
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        style={{ position: 'absolute', top: 0, left: 0, overflow: 'visible' }}
      >
        <defs>
          <filter id={filterId} x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur stdDeviation="2" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* Outer rotating dashed ring */}
        <circle
          cx={size / 2}
          cy={size / 2}
          r={outerR}
          fill="none"
          stroke={c.stroke}
          strokeWidth="1"
          strokeDasharray="4 6"
          opacity="0.5"
          filter={`url(#${filterId})`}
          style={{
            transformOrigin: `${size / 2}px ${size / 2}px`,
            animation: `ring-rotate ${dur} linear infinite`,
          }}
        />

        {/* Background track */}
        <circle
          cx={size / 2}
          cy={size / 2}
          r={innerR}
          fill="none"
          stroke={c.stroke}
          strokeWidth="3"
          opacity="0.1"
        />

        {/* Progress arc */}
        <circle
          cx={size / 2}
          cy={size / 2}
          r={innerR}
          fill="none"
          stroke={c.stroke}
          strokeWidth="3"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={dashOffset}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
          filter={`url(#${filterId})`}
          style={{ transition: 'stroke-dashoffset 0.8s ease' }}
        />

        {/* Counter-rotating middle segment */}
        <circle
          cx={size / 2}
          cy={size / 2}
          r={midR}
          fill="none"
          stroke={c.stroke}
          strokeWidth="1"
          strokeDasharray="8 40"
          opacity="0.3"
          style={{
            transformOrigin: `${size / 2}px ${size / 2}px`,
            animation: `ring-counter-rotate ${dur} linear infinite`,
          }}
        />

        {/* Center text */}
        {label && (
          <text
            x={size / 2}
            y={size / 2}
            textAnchor="middle"
            dominantBaseline="middle"
            dy={sublabel ? '-0.5em' : '0'}
            fill={c.text}
            fontSize={size / 5}
            fontWeight="700"
            fontFamily="system-ui, sans-serif"
          >
            {label}
          </text>
        )}
        {sublabel && (
          <text
            x={size / 2}
            y={size / 2}
            textAnchor="middle"
            dominantBaseline="middle"
            dy={label ? '0.9em' : '0'}
            fill={c.text}
            fontSize={size / 7}
            opacity="0.7"
            fontFamily="system-ui, sans-serif"
          >
            {sublabel}
          </text>
        )}
      </svg>
    </div>
  )
}
