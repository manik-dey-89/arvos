'use client'

import React from 'react'

type Variant =
  | 'horizontal'
  | 'vertical'
  | 'emblem'
  | 'monochrome-white'
  | 'monochrome-black'
  | 'cyan-neon'

interface ArvosLogoProps {
  variant?: Variant
  size?: number
  className?: string
  showGlow?: boolean
  alt?: string
}

/**
 * EmblemPaths — exact SVG paths from the reference source, normalised to
 * a 1000×1000 viewBox so every coordinate matches the provided SVG 1:1.
 *
 * Structure (from the provided SVG):
 *
 * HEX FRAME — three separate open strokes (not a closed polygon):
 *   • Left side + top-left arc
 *   • Right side + top-right arc
 *   • Bottom flat span
 *
 * "AI" LETTERFORM — four strokes:
 *   • A outer left leg (with rounded foot loop on the left)
 *   • A outer right leg (with rounded foot loop on the right)
 *   • A inner triangle (smaller open A inside)
 *   • A inner left foot / bottom-left serif curve
 *
 * BEAM — single straight diagonal line, lower-left to upper-right
 *
 * NODE — two concentric circles at centre (500, 512)
 *
 * HIGHLIGHTS — the same strokes repeated in white at reduced opacity
 *   to create the neon double-line tube appearance.
 *
 * When showGlow=true (or variant=cyan-neon) the CSS drop-shadow is applied
 * externally; for the cyan-neon SVG variant the glow filters are embedded.
 */

// ─────────────────────────────────────────────────────────────────────────────
// Colour helpers
// ─────────────────────────────────────────────────────────────────────────────

type Colors = {
  hex: string          // outer hex frame stroke
  main: string         // A legs + beam (thick outer stroke)
  beam: string         // beam line (uses same main for mono; gradient otherwise)
  highlight: string    // white inner highlight stroke
  nodeFill: string     // inner circle fill
  nodeRing: string     // outer circle stroke
  nodeFill2: string    // second inner fill circle
}

function getColors(variant: Variant, gradIds: GradIds): Colors {
  if (variant === 'monochrome-white') {
    return {
      hex: '#FFFFFF', main: '#FFFFFF', beam: '#FFFFFF',
      highlight: '#FFFFFF', nodeFill: '#FFFFFF', nodeRing: '#FFFFFF', nodeFill2: '#FFFFFF',
    }
  }
  if (variant === 'monochrome-black') {
    return {
      hex: '#000000', main: '#000000', beam: '#000000',
      highlight: '#000000', nodeFill: '#000000', nodeRing: '#000000', nodeFill2: '#000000',
    }
  }
  // cyan / neon / default
  return {
    hex: `url(#${gradIds.hex})`,
    main: `url(#${gradIds.main})`,
    beam: `url(#${gradIds.beam})`,
    highlight: '#EAFBFF',
    nodeFill: '#06111F',
    nodeRing: '#EAFBFF',
    nodeFill2: '#00E5E8',
  }
}

type GradIds = { hex: string; main: string; beam: string; glow: string; ambient: string }

// ─────────────────────────────────────────────────────────────────────────────
// Defs (gradients + filters) — only rendered for colour variants
// ─────────────────────────────────────────────────────────────────────────────

function EmbleмDefs({ ids }: { ids: GradIds }) {
  return (
    <defs>
      <radialGradient id="bg-grad-emb" cx="50%" cy="50%" r="70%">
        <stop offset="0%"   stopColor="#06111F" />
        <stop offset="65%"  stopColor="#040B14" />
        <stop offset="100%" stopColor="#03070D" />
      </radialGradient>

      <linearGradient id={ids.main} x1="15%" y1="10%" x2="85%" y2="90%">
        <stop offset="0%"   stopColor="#EAFBFF" />
        <stop offset="28%"  stopColor="#00E5E8" />
        <stop offset="70%"  stopColor="#00C8D2" />
        <stop offset="100%" stopColor="#16A8FF" />
      </linearGradient>

      <linearGradient id={ids.hex} x1="20%" y1="15%" x2="80%" y2="85%">
        <stop offset="0%"   stopColor="#00E5E8" />
        <stop offset="50%"  stopColor="#00C8D2" />
        <stop offset="100%" stopColor="#16A8FF" />
      </linearGradient>

      <linearGradient id={ids.beam} x1="20%" y1="78%" x2="85%" y2="32%">
        <stop offset="0%"   stopColor="#00E5E8" />
        <stop offset="45%"  stopColor="#EAFBFF" />
        <stop offset="100%" stopColor="#00E5E8" />
      </linearGradient>

      <filter id={ids.glow} x="-30%" y="-30%" width="160%" height="160%">
        <feGaussianBlur in="SourceGraphic" stdDeviation="12" result="blur1" />
        <feGaussianBlur in="SourceGraphic" stdDeviation="4"  result="blur2" />
        <feMerge>
          <feMergeNode in="blur1" />
          <feMergeNode in="blur2" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>

      <filter id={ids.ambient} x="-40%" y="-40%" width="180%" height="180%">
        <feGaussianBlur in="SourceGraphic" stdDeviation="24" result="wideBlur" />
        <feColorMatrix in="wideBlur" type="matrix"
          values="0 0 0 0 0
                  0 0 0 0 0.898
                  0 0 0 0 0.910
                  0 0 0 0.45 0" result="coloredBlur" />
        <feMerge>
          <feMergeNode in="coloredBlur" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>
    </defs>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// The actual mark paths — coordinates are 1:1 from the provided SVG source
// ─────────────────────────────────────────────────────────────────────────────

function EmblemPaths({ c, glowId, useGlow }: { c: Colors; glowId: string; useGlow: boolean }) {
  const gf = useGlow ? `url(#${glowId})` : undefined

  return (
    <g>
      {/* ── HEX FRAME: three open segments ─────────────────────────────── */}
      {/* Left side: upper-left arc + left vertical */}
      <path
        d="M 412 152 L 182 284 Q 152 302 152 336 L 152 664 Q 152 686 166 702"
        fill="none" stroke={c.hex} strokeWidth="20"
        strokeLinecap="round" strokeLinejoin="round"
        filter={gf}
      />
      {/* Right side: upper-right arc + right vertical */}
      <path
        d="M 588 152 L 818 284 Q 848 302 848 336 L 848 664 Q 848 686 834 702"
        fill="none" stroke={c.hex} strokeWidth="20"
        strokeLinecap="round" strokeLinejoin="round"
        filter={gf}
      />
      {/* Bottom flat span */}
      <path
        d="M 310 784 L 474 878 Q 500 892 526 878 L 690 784"
        fill="none" stroke={c.hex} strokeWidth="20"
        strokeLinecap="round" strokeLinejoin="round"
        filter={gf}
      />

      {/* ── "AI" LETTERFORM: thick outer strokes ────────────────────────── */}
      {/* A outer left leg (tall, with curved bottom-left foot loop) */}
      <path
        d="M 218 625 L 454 142 Q 500 72 546 142 L 656 376"
        fill="none" stroke={c.main} strokeWidth="24"
        strokeLinecap="round" strokeLinejoin="round"
        filter={gf}
      />
      {/* A outer right leg (with curved bottom-right foot loop) */}
      <path
        d="M 692 454 L 802 688 Q 834 756 778 784 Q 722 810 688 742 L 580 510"
        fill="none" stroke={c.main} strokeWidth="24"
        strokeLinecap="round" strokeLinejoin="round"
        filter={gf}
      />
      {/* Inner A triangle */}
      <path
        d="M 392 536 L 500 318 L 566 458"
        fill="none" stroke={c.main} strokeWidth="22"
        strokeLinecap="round" strokeLinejoin="round"
        filter={gf}
      />
      {/* Bottom-left foot / serif curve */}
      <path
        d="M 366 632 L 310 744 Q 278 808 220 782 Q 166 756 206 694 Q 222 672 254 654"
        fill="none" stroke={c.main} strokeWidth="24"
        strokeLinecap="round" strokeLinejoin="round"
        filter={gf}
      />

      {/* ── DIAGONAL BEAM ───────────────────────────────────────────────── */}
      <line
        x1="230" y1="668" x2="836" y2="318"
        stroke={c.beam} strokeWidth="20" strokeLinecap="round"
        filter={gf}
      />

      {/* ── NODE CIRCLES ────────────────────────────────────────────────── */}
      {/* Outer dark ring */}
      <circle cx="500" cy="512" r="34"
        fill={c.nodeFill} stroke={c.nodeRing} strokeWidth="14"
        filter={gf}
      />
      {/* Inner glow fill */}
      <circle cx="500" cy="512" r="22"
        fill={c.nodeFill2} opacity="0.9"
      />

      {/* ── WHITE HIGHLIGHT LAYER (neon double-line tube effect) ─────────── */}
      {/* Repeats every thick stroke in white at reduced opacity */}
      <path
        d="M 218 625 L 454 142 Q 500 72 546 142 L 656 376"
        fill="none" stroke={c.highlight} strokeWidth="6"
        strokeLinecap="round" opacity="0.85"
      />
      <path
        d="M 692 454 L 802 688 Q 834 756 778 784 Q 722 810 688 742 L 580 510"
        fill="none" stroke={c.highlight} strokeWidth="6"
        strokeLinecap="round" opacity="0.85"
      />
      <path
        d="M 392 536 L 500 318 L 566 458"
        fill="none" stroke={c.highlight} strokeWidth="5"
        strokeLinecap="round" opacity="0.85"
      />
      <path
        d="M 366 632 L 310 744 Q 278 808 220 782 Q 166 756 206 694 Q 222 672 254 654"
        fill="none" stroke={c.highlight} strokeWidth="6"
        strokeLinecap="round" opacity="0.85"
      />
      <line
        x1="230" y1="668" x2="836" y2="318"
        stroke={c.highlight} strokeWidth="7" strokeLinecap="round" opacity="0.95"
      />
      {/* Top highlight circle */}
      <circle cx="500" cy="512" r="26"
        fill={c.nodeFill2} stroke={c.highlight} strokeWidth="6"
      />
    </g>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// Public component
// ─────────────────────────────────────────────────────────────────────────────

export function ArvosLogo({
  variant = 'horizontal',
  size,
  className,
  showGlow = false,
  alt,
}: ArvosLogoProps) {
  const ariaLabel = alt ?? 'ARVOS AI Assistant logo'

  // Unique ID suffix so multiple instances on the same page don't clash
  const uid = React.useId().replace(/:/g, '')

  const ids: GradIds = {
    hex:     `hex-${uid}`,
    main:    `main-${uid}`,
    beam:    `beam-${uid}`,
    glow:    `glow-${uid}`,
    ambient: `ambient-${uid}`,
  }

  const isMono = variant === 'monochrome-white' || variant === 'monochrome-black'
  const useGradients = !isMono
  const useGlowFilter = useGradients   // embed filter for all colour variants

  const c = getColors(variant, ids)

  const cssGlow: React.CSSProperties = showGlow
    ? { filter: 'drop-shadow(0 0 10px #00E5E8) drop-shadow(0 0 24px #00C8D2)' }
    : {}

  // ── emblem only ──────────────────────────────────────────────────────────
  if (variant === 'emblem') {
    const h = size ?? 40
    return (
      <svg viewBox="0 0 1000 1000" height={h} width={h}
        fill="none" role="img" aria-label={ariaLabel}
        className={className} style={cssGlow}
      >
        {useGradients && <EmbleмDefs ids={ids} />}
        <EmblemPaths c={c} glowId={ids.glow} useGlow={useGlowFilter} />
      </svg>
    )
  }

  // ── vertical ─────────────────────────────────────────────────────────────
  if (variant === 'vertical') {
    const h = size ?? 160
    const w = Math.round(h * 0.75)
    const tc = isMono
      ? (variant === 'monochrome-white' ? '#FFFFFF' : '#000000')
      : '#00E5E8'
    return (
      <svg viewBox="0 0 1000 1250" height={h} width={w}
        fill="none" role="img" aria-label={ariaLabel}
        className={className} style={cssGlow}
      >
        {useGradients && <EmbleмDefs ids={ids} />}
        <EmblemPaths c={c} glowId={ids.glow} useGlow={useGlowFilter} />
        <g fontFamily="Sora, sans-serif" fill={tc} textAnchor="middle">
          <text x="500" y="1090" fontSize="130" fontWeight="700" letterSpacing="30">ARVOS</text>
        </g>
      </svg>
    )
  }

  // ── horizontal, monochrome-white, monochrome-black, cyan-neon ────────────
  // Render emblem SVG + HTML text side by side — avoids SVG text clipping issues
  const emblemH = size ?? 48
  const tc = isMono
    ? (variant === 'monochrome-white' ? '#FFFFFF' : '#000000')
    : '#EAFBFF'
  const fontSize = Math.round(emblemH * 0.55)

  return (
    <div
      className={className}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: Math.round(emblemH * 0.25),
        ...cssGlow,
      }}
      role="img"
      aria-label={ariaLabel}
    >
      {/* Emblem — pure SVG, no text */}
      <svg viewBox="0 0 1000 1000" height={emblemH} width={emblemH}
        fill="none" aria-hidden="true"
      >
        {useGradients && <EmbleмDefs ids={ids} />}
        <EmblemPaths c={c} glowId={ids.glow} useGlow={useGlowFilter} />
      </svg>
      {/* Wordmark — real HTML text, never clips */}
      <span style={{
        fontFamily: 'Sora, sans-serif',
        fontSize,
        fontWeight: 700,
        letterSpacing: Math.round(emblemH * 0.08),
        color: tc,
        lineHeight: 1,
        whiteSpace: 'nowrap',
      }}>
        ARVOS
      </span>
    </div>
  )
}
