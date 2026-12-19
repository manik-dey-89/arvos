# Implementation Plan — ARVOS Animation Upgrade

Ordered by dependency. Each item leaves the codebase buildable.
Run `npx tsc --noEmit` from `d:\ARVOS_AI_Assistant_MARK_I\frontend` after each step to confirm zero TypeScript errors.

---

- [ ] 1. **Add all new CSS keyframes and utility classes to `globals.css`**

  Append the following blocks to the end of `globals.css`, after the existing `.arvos-text-gradient` rule.
  Do not remove any existing rules.

  Add an `@property` declaration for `--border-angle`:
  ```css
  @property --border-angle {
    syntax: '<angle>';
    inherits: false;
    initial-value: 0deg;
  }
  ```

  Add these keyframes:
  ```css
  @keyframes border-spin       { to { --border-angle: 360deg } }
  @keyframes shimmer            { 0%{transform:translateX(-100%)} 100%{transform:translateX(100%)} }
  @keyframes nav-shimmer        { 0%{opacity:0;transform:scaleX(0)} 50%{opacity:1} 100%{opacity:0;transform:scaleX(1)} }
  @keyframes breathing          { 0%,100%{transform:scale(1)} 50%{transform:scale(1.04)} }
  @keyframes scan-sweep         { 0%{transform:translateY(-100%)} 100%{transform:translateY(100vh)} }
  @keyframes orbit              { from{transform:rotate(0deg) translateX(80px)} to{transform:rotate(360deg) translateX(80px)} }
  @keyframes ring-rotate        { from{transform:rotate(0deg)} to{transform:rotate(360deg)} }
  @keyframes ring-counter-rotate{ from{transform:rotate(0deg)} to{transform:rotate(-360deg)} }
  @keyframes neon-flicker       { 0%,100%{opacity:1} 92%{opacity:1} 93%{opacity:0.8} 94%{opacity:1} 96%{opacity:0.9} }
  @keyframes aurora-flow        { 0%,100%{transform:translate(0%,0%) rotate(0deg) scale(1);opacity:0.6}
                                   33%{transform:translate(4%,-5%) rotate(130deg) scale(1.12);opacity:0.8}
                                   66%{transform:translate(-3%,4%) rotate(260deg) scale(0.88);opacity:0.5} }
  ```

  Add utility classes:
  ```css
  .animate-breathing  { animation: breathing 3s ease-in-out infinite; }
  .animate-orbit      { animation: orbit 4s linear infinite; }
  .animate-ring-rotate{ animation: ring-rotate 3s linear infinite; }
  .animate-ring-cr    { animation: ring-counter-rotate 4s linear infinite; }
  .animate-neon-flicker{ animation: neon-flicker 4s ease-in-out infinite; }

  .animate-shimmer { overflow:hidden; position:relative; }
  .animate-shimmer::after {
    content:'';
    position:absolute;
    inset:0;
    background:linear-gradient(90deg,transparent,rgba(6,182,212,0.15),transparent);
    animation:shimmer 2s infinite;
  }
  ```

  Add animated gradient border classes — uses the `::before` / `::after` pseudo-element technique
  so the inner background remains visible.  Add below the shimmer utility:
  ```css
  /* Animated conic-gradient spinning border */
  .glass-card-animated {
    position: relative;
    border-radius: 1rem;
    padding: 1px;                   /* space for the border layer */
    background: transparent;
  }
  .glass-card-animated::before {
    content:'';
    position:absolute;
    inset:0;
    border-radius:inherit;
    background: conic-gradient(
      from var(--border-angle),
      rgba(6,182,212,0.6),
      rgba(139,92,246,0.6),
      rgba(168,85,247,0.4),
      rgba(6,182,212,0.6)
    );
    animation: border-spin 4s linear infinite;
    z-index:0;
  }
  .glass-card-animated::after {
    content:'';
    position:absolute;
    inset:1px;
    border-radius:calc(1rem - 1px);
    background: rgba(2,8,23,0.85);
    backdrop-filter: blur(16px);
    -webkit-backdrop-filter: blur(16px);
    z-index:1;
  }
  /* Children must sit above the pseudo-elements */
  .glass-card-animated > * { position:relative; z-index:2; }

  /* Slower 8-second variant */
  .glass-card-animated-slow::before { animation-duration: 8s; }
  ```

  Also add reduced-motion wrapper (wraps all new keyframe references):
  ```css
  @media (prefers-reduced-motion: reduce) {
    .glass-card-animated::before,
    .animate-breathing,
    .animate-orbit,
    .animate-ring-rotate,
    .animate-ring-cr,
    .animate-neon-flicker,
    .animate-shimmer::after { animation: none !important; }
  }
  ```

  Files: `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\app\globals.css`

  Verify: `npx tsc --noEmit` — zero errors (pure CSS, no TS involved; run to confirm no accidental file corruption).

---

- [ ] 2. **Add animation tokens to `tailwind.config.js`**

  Inside `theme.extend.animation`, add these entries alongside the existing ones:
  ```js
  'border-spin':          'border-spin 4s linear infinite',
  'border-spin-slow':     'border-spin 8s linear infinite',
  'breathing':            'breathing 3s ease-in-out infinite',
  'scan-sweep':           'scan-sweep 8s linear infinite',
  'orbit':                'orbit 4s linear infinite',
  'ring-rotate':          'ring-rotate 3s linear infinite',
  'ring-counter-rotate':  'ring-counter-rotate 4s linear infinite',
  'shimmer':              'shimmer 2s infinite',
  'nav-shimmer':          'nav-shimmer 0.5s ease both',
  'neon-flicker':         'neon-flicker 4s ease-in-out infinite',
  'aurora-flow':          'aurora-flow 25s ease-in-out infinite',
  ```

  Inside `theme.extend.keyframes`, add matching keyframe definitions for `border-spin`,
  `breathing`, `scan-sweep`, `orbit`, `ring-rotate`, `ring-counter-rotate`, `shimmer`,
  `nav-shimmer`, `neon-flicker`, and `aurora-flow` — mirroring the values written to
  `globals.css` in step 1 so Tailwind utility classes (e.g. `animate-breathing`) work
  interchangeably with the raw CSS classes.

  Files: `d:\ARVOS_AI_Assistant_MARK_I\frontend\tailwind.config.js`

  Verify: `npx tsc --noEmit` — zero errors.

---

- [ ] 3. **Create `AnimatedBackground.tsx`**

  Create `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\AnimatedBackground.tsx`
  as a `'use client'` component.

  Structure:
  - Outer wrapper: `position:fixed, inset:0, pointerEvents:none, zIndex:0, overflow:hidden`.
  - **Aurora blobs** — three `<div>` elements using inline styles for `position:absolute`,
    `borderRadius:9999px`, `background: radial-gradient(ellipse, <color> 0%, transparent 70%)`,
    `width/height` of 70–80vw, positioned at top-left, bottom-right, and center respectively.
    Apply `className="animate-[aurora-flow_30s_ease-in-out_infinite]"` for blob 1,
    `"animate-[aurora-flow_35s_ease-in-out_infinite_reverse]"` for blob 2, and
    `"animate-[aurora-flow_25s_ease-in-out_infinite_3s]"` for blob 3.
    Colors: cyan `rgba(6,182,212,0.12)`, violet `rgba(139,92,246,0.10)`, purple `rgba(168,85,247,0.08)`.
  - **Canvas particle system** — a `<canvas ref={canvasRef}` with
    `style={{position:'fixed',inset:0,zIndex:1,pointerEvents:'none',width:'100%',height:'100%'}}`.
    In a `useEffect` (cleanup returns cancel RAF):
    - Set `canvas.width = window.innerWidth; canvas.height = window.innerHeight`.
    - Re-size on `window.resize`.
    - Initialise 80 particles: each has `x` (random 0–width), `y` (random 0–height),
      `vy` (random –0.3 to –0.8 — drifts upward), `vx` (random –0.15 to +0.15),
      `radius` (random 1–2.5), `opacity` (random 0.1–0.4), `color` cycles among
      `'rgba(6,182,212,'`, `'rgba(139,92,246,'`, `'rgba(168,85,247,'`.
    - RAF loop: for each particle call `ctx.beginPath(); ctx.arc(x, y, r, 0, 2*Math.PI);
      ctx.fillStyle = color+opacity+')'; ctx.fill()`.
      Move: `x += vx; y += vy`. When `y < -10` reset to `y = height + 10`, randomise `x`.
    - Wrap the entire effect in `if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return`.
  - **Energy stream lines** — 4 `<div>` elements with
    `position:absolute, height:1px, width:40–60vw, background:linear-gradient(90deg, transparent, rgba(6,182,212,0.3), transparent)`,
    rotated –35deg to –45deg via `transform:rotate(Xdeg)`, animated with
    `animation: scan-sweep Xs linear infinite` where X is 12, 16, 20, 24 for each line,
    `animationDelay` staggered at 0, 3s, 6s, 9s.
  - **Scan line sweep** — one `<div>` with
    `position:absolute, left:0, right:0, height:2px,
     background:linear-gradient(90deg, transparent, rgba(6,182,212,0.15), transparent),
     animation: scan-sweep 8s linear infinite`.

  All animation elements wrapped in a single outer `@media` check: use the
  `prefers-reduced-motion` guard already in globals.css plus the JS guard in the canvas effect.

  Export as `export function AnimatedBackground()`.

  Files: `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\AnimatedBackground.tsx`

  Verify: `npx tsc --noEmit` — zero errors.

---

- [ ] 4. **Swap `aurora-bg` div for `<AnimatedBackground />` in `layout.tsx`**

  In `layout.tsx`, add import:
  ```tsx
  import { AnimatedBackground } from '@/components/AnimatedBackground'
  ```

  Replace the existing block:
  ```tsx
  {/* Aurora background layers */}
  <div className="aurora-bg" aria-hidden="true">
    <div className="aurora-layer-3" />
  </div>
  ```
  with:
  ```tsx
  <AnimatedBackground />
  ```

  The `app-shell-bg` div and all other layout structure are unchanged.

  Files: `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\app\layout.tsx`

  Verify: `npx tsc --noEmit` — zero errors. Open `http://localhost:3000` and confirm visible
  moving background particles and aurora blobs (run `npm run dev` from the frontend dir).

---

- [ ] 5. **Create `EnergyRing.tsx` SVG component**

  Create `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\EnergyRing.tsx`
  as a `'use client'` component.

  Props interface:
  ```ts
  interface EnergyRingProps {
    size: number          // px — sets viewBox width/height
    color: 'cyan' | 'violet' | 'purple'
    value: number         // 0–100, drives stroke-dashoffset on the arc
    label: string
    sublabel?: string
    speed?: 'slow' | 'medium' | 'fast'
  }
  ```

  Color map (hex values used in SVG `stroke`):
  - cyan: `#06b6d4`
  - violet: `#8b5cf6`
  - purple: `#a855f7`

  Speed → animation duration map:
  - slow: `6s`
  - medium: `3s`
  - fast: `1.5s`

  SVG structure (all within a single `<svg>` with `viewBox={`0 0 ${size} ${size}`}`):
  - **Filter** `<defs>`: `<filter id=\`glow-${color}\`>` with
    `<feGaussianBlur stdDeviation="3" result="blur"/>` and
    `<feMerge>` combining `blur` and `SourceGraphic`. Use a unique `id` per color.
  - **Outer dashed ring** (radius = size/2 - 4):
    `<circle stroke={hex} strokeWidth="1" strokeDasharray="4 6" fill="none"
     style={{transformOrigin:'center', animation:`ring-rotate ${speedDuration} linear infinite`}}`
  - **Inner progress arc** (radius = size/2 - 10):
    `circumference = 2 * Math.PI * r`
    `dashoffset = circumference - (value/100) * circumference`
    `<circle stroke={hex} strokeWidth="3" fill="none" strokeLinecap="round"
     strokeDasharray={circumference} strokeDashoffset={dashoffset}
     transform={`rotate(-90 ${size/2} ${size/2})`}
     style={{transition:'stroke-dashoffset 0.8s ease', filter:`url(#glow-${color})`}}/>`
  - **Middle counter-rotating segment** (radius = size/2 - 7):
    `strokeDasharray="20 60"` to give a segmented look, animated with `ring-counter-rotate`.
  - **Center label** — two `<text>` elements centered at `x={size/2} y={size/2}`:
    `dy="-0.2em"` for `label` (fontWeight bold, fill white, fontSize size/5),
    `dy="1.2em"` for `sublabel` (fill hex, fontSize size/7).

  Export as `export function EnergyRing(...)`.

  Files: `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\EnergyRing.tsx`

  Verify: `npx tsc --noEmit` — zero errors.

---

- [ ] 6. **Create `LiveActivityChart.tsx` decorative SVG chart**

  Create `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\LiveActivityChart.tsx`
  as a `'use client'` component.

  State:
  - `points: number[]` — initialise with 20 random values in range [20, 90].
  - `animating: boolean` — tracks whether the line-draw animation is running.

  Effect: every 3000 ms, replace `points` with a new array of 20 random values, then
  toggle a CSS class that re-triggers the `stroke-dashoffset` draw animation by
  momentarily removing and re-applying it.

  SVG layout (`viewBox="0 0 400 100"`, `preserveAspectRatio="none"`,
  `width="100%"`, `height="100%"`):
  - Coordinate mapping: `x = (i / (points.length-1)) * 400`,
    `y = 100 - (p / 100) * 80 - 10` (leaves 10px margin top/bottom).
  - **Grid lines** — 4 horizontal `<line>` elements at y = 10, 36, 62, 88,
    `stroke="rgba(6,182,212,0.1)"`, `strokeWidth="1"`.
  - **Gradient fill** — `<defs>` with a `<linearGradient id="chart-fill" x1="0" y1="0" x2="0" y2="1">`,
    stops: `rgba(6,182,212,0.4)` at 0% and `rgba(6,182,212,0)` at 100%.
  - **Fill polygon** — `<path>` using the same polyline path but closed back to the bottom
    corners, `fill="url(#chart-fill)"`, no stroke.
  - **Line path** — `<path d={polylineD}` where `polylineD` is a smooth cubic bezier
    built from the points array. Use `M x0,y0 C cx1,cy1 cx2,cy2 x1,y1 …` or simpler
    quadratic `Q`. Alternatively, use a straight polyline `d` for correctness:
    `M ${pts[0]} L ${pts.slice(1).join(' L ')}` where each point is `${x},${y}`.
    Apply: `stroke="url(#line-gradient)"`, `strokeWidth="2"`, `fill="none"`,
    `strokeLinecap="round"`, `className="chart-line"` (defined in globals.css or via style),
    animated with `stroke-dashoffset` using a CSS animation `chart-draw` (see below).
  - **Glow filter** in defs: `<filter id="line-glow">` with blur stdDeviation 3.
  - **Data point dots** — `{points.map((p,i) => <circle cx={x} cy={y} r="2.5"
    fill="#06b6d4" filter="url(#line-glow)" className="animate-[neon-pulse_2s_ease-in-out_infinite]"
    style={{animationDelay:`${i*0.1}s`}} />)}`.
  - **Gradient for line stroke** — `<linearGradient id="line-gradient" x1="0" y1="0" x2="1" y2="0">`,
    stops: `#06b6d4` at 0%, `#8b5cf6` at 100%.

  Add the chart-draw keyframe inline as a `<style>` tag inside the component (avoids globals.css
  dependency on computed lengths):
  ```tsx
  <style>{`
    .chart-line { stroke-dasharray: 1200; stroke-dashoffset: 1200;
                  animation: chart-draw 1.5s ease forwards; }
    @keyframes chart-draw { to { stroke-dashoffset: 0; } }
  `}</style>
  ```

  Header of the component: render a flex row with:
  - `<span className="text-xs font-semibold text-slate-400 uppercase tracking-wide">System Activity</span>`
  - A blinking LIVE badge: `<span className="animate-pulse text-[10px] font-bold text-cyan-400 px-2 py-0.5 rounded-full border border-cyan-500/40 bg-cyan-500/10">LIVE</span>`

  Wrap the whole component in a `glass-card p-4 rounded-2xl` div.

  Export as `export function LiveActivityChart()`.

  Also add `@keyframes chart-draw` to `globals.css` at the end of step 1 (or append here if
  implementing separately):
  ```css
  @keyframes chart-draw { from { stroke-dashoffset: 1200; } to { stroke-dashoffset: 0; } }
  ```

  Files:
  - `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\LiveActivityChart.tsx`
  - `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\app\globals.css` (append `chart-draw` keyframe)

  Verify: `npx tsc --noEmit` — zero errors.

---

- [ ] 7. **Upgrade `page.tsx` — DashboardCard 3D tilt, Sidebar animated indicator, VoiceAssistantPage, DashboardPage header**

  This is the largest single-file change. Make all modifications in one pass.

  ### 7a — DashboardCard 3D tilt (replace `whileHover`)

  Add these imports at the top of `page.tsx` (Framer Motion — already installed):
  ```tsx
  import { useMotionValue, useSpring } from 'framer-motion'
  ```

  Rewrite the `DashboardCard` function component:
  - Add `const ref = useRef<HTMLDivElement>(null)`.
  - Add motion values:
    ```tsx
    const rawRotateX = useMotionValue(0)
    const rawRotateY = useMotionValue(0)
    const rotateX = useSpring(rawRotateX, { stiffness: 150, damping: 20 })
    const rotateY = useSpring(rawRotateY, { stiffness: 150, damping: 20 })
    const lightX = useMotionValue(50)
    const lightY = useMotionValue(50)
    ```
  - Add `onMouseMove` handler:
    ```tsx
    const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
      const rect = ref.current?.getBoundingClientRect()
      if (!rect) return
      const cx = rect.left + rect.width / 2
      const cy = rect.top + rect.height / 2
      const dx = (e.clientX - cx) / (rect.width / 2)
      const dy = (e.clientY - cy) / (rect.height / 2)
      rawRotateY.set(dx * 8)
      rawRotateX.set(-dy * 8)
      lightX.set(((e.clientX - rect.left) / rect.width) * 100)
      lightY.set(((e.clientY - rect.top) / rect.height) * 100)
    }
    ```
  - Add `onMouseLeave`:
    ```tsx
    const handleMouseLeave = () => {
      rawRotateX.set(0); rawRotateY.set(0)
      lightX.set(50); lightY.set(50)
    }
    ```
  - Change the outer `motion.div` to:
    ```tsx
    <motion.div
      ref={ref}
      layout
      style={{ rotateX, rotateY, transformPerspective: 1000 }}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      className={`glass-card-animated glass-card-animated-slow rounded-2xl overflow-hidden ...`}
    >
    ```
    Keep all existing `className` and child JSX intact; only replace the `whileHover` prop
    and add `style`, `onMouseMove`, `onMouseLeave`, `ref`.
  - Inside the `motion.div`, add a light reflection overlay **before** the button:
    ```tsx
    <motion.div
      className="pointer-events-none absolute inset-0 rounded-2xl z-10"
      style={{
        background: lightX.to(x => lightY.get()
          ? `radial-gradient(circle at ${x}% ${lightY.get()}%, rgba(6,182,212,0.08), transparent 60%)`
          : 'none')
      }}
    />
    ```
    Because `lightY.get()` inside `lightX.to()` doesn't reactively update, use a simpler static
    approach: render the overlay with `useTransform`:
    ```tsx
    import { useTransform } from 'framer-motion'
    // ...
    const overlayBg = useTransform(
      [lightX, lightY],
      ([x, y]) => `radial-gradient(circle at ${x}% ${y}%, rgba(6,182,212,0.08), transparent 60%)`
    )
    // In JSX:
    <motion.div className="pointer-events-none absolute inset-0 rounded-2xl z-10"
      style={{ background: overlayBg }} />
    ```

  ### 7b — Sidebar animated active indicator

  Modify the `Sidebar` component's `navItems.map` block:
  - Wrap the `nav` block in `<nav className="flex-1 p-4 space-y-2 relative">`.
  - Inside each nav button, **replace** the existing `border-l-2 border-l-cyan-500/60` active
    styling on the button class with just the background/text color part.
  - **Add** a Framer Motion `<motion.div>` with `layoutId="active-indicator"` that renders
    only when `activeTab === item.id`:
    ```tsx
    {activeTab === item.id && (
      <motion.div
        layoutId="active-indicator"
        className="absolute inset-0 rounded-xl bg-gradient-to-r from-cyan-500/10 via-violet-600/10 to-purple-500/10 border border-cyan-500/20"
        transition={{ type: 'spring', stiffness: 300, damping: 30 }}
      />
    )}
    ```
    Wrap the button content in `<span className="relative z-10 flex items-center gap-3 w-full">`.
  - Add a nav shimmer effect on hover. On each button add an `::after`-driven shimmer via
    `className` that includes `animate-shimmer` when hovered. Use a local `useState` per item or
    simply add `group` and add an inner span:
    ```tsx
    <span className="absolute inset-0 rounded-xl opacity-0 group-hover:opacity-100
      bg-gradient-to-r from-transparent via-cyan-500/10 to-transparent
      transition-opacity duration-300" />
    ```
  - Add a pulsing glow behind the ARVOS logo area. Inside the logo section `<div className="p-6 border-b...">`, add:
    ```tsx
    <div className="absolute inset-0 opacity-20 pointer-events-none"
      style={{background:'radial-gradient(ellipse at center, rgba(6,182,212,0.15) 0%, transparent 70%)',
              animation:'breathing 4s ease-in-out infinite'}} />
    ```
  - Add a subtle animated gradient shift to the sidebar background. On the `<motion.aside>`:
    add `style={{backgroundImage:'linear-gradient(180deg, rgba(6,182,212,0.03) 0%, transparent 50%, rgba(139,92,246,0.03) 100%)'}}`.
    This is additive — keep all existing `className` on the aside.

  ### 7c — VoiceAssistantPage: breathing orb + 3 idle pulse rings + EnergyRings

  At the top of `page.tsx`, add:
  ```tsx
  import { EnergyRing } from '@/components/EnergyRing'
  ```

  In `VoiceAssistantPage`, in the orb section, the existing `button` already has the orb.
  - **Breathing animation** — add `className` condition: when `vs === 'idle'` add
    `animate-breathing` to the button's existing className string.
    Current class computation is a template literal — append:
    `${vs === 'idle' ? ' animate-breathing' : ''}`.
  - **3 idle pulse rings** — the existing code shows `[0,1,2].map` rings only when
    `isListening || isSpeaking`. Add a separate set of rings for the idle state:
    ```tsx
    {vs === 'idle' && [0, 1, 2].map(i => (
      <motion.div key={`idle-ring-${i}`}
        className="absolute rounded-full border border-cyan-500/15"
        style={{ width: 176 + i*48, height: 176 + i*48 }}
        animate={{ scale: [1, 1.08, 1], opacity: [0.3 - i*0.08, 0.1, 0.3 - i*0.08] }}
        transition={{ repeat: Infinity, duration: 2 + i*0.5, delay: i*0.6, ease: 'easeInOut' }}
      />
    ))}
    ```
  - **Decorative EnergyRings below the orb** — in the idle state area, after the status text
    section, add:
    ```tsx
    {vs === 'idle' && (
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.3 }}
        className="flex gap-6 justify-center pt-4"
      >
        <EnergyRing size={72} color="cyan"   value={87} label="SYS" sublabel="87%" speed="slow" />
        <EnergyRing size={72} color="violet" value={64} label="AI"  sublabel="64%" speed="medium" />
        <EnergyRing size={72} color="purple" value={95} label="NET" sublabel="95%" speed="slow" />
      </motion.div>
    )}
    ```
  - **Thinking state particles** — when `vs === 'thinking'`, add 6 small orbiting dots around
    the orb using CSS `animate-orbit`:
    ```tsx
    {vs === 'thinking' && [0,1,2,3,4,5].map(i => (
      <div key={i}
        className="absolute w-2 h-2 rounded-full bg-violet-400"
        style={{
          top: '50%', left: '50%', marginTop: -4, marginLeft: -4,
          animation: `orbit 2s linear infinite`,
          animationDelay: `${i * (2/6)}s`,
          transformOrigin: `${80 + i*5}px 0px`,
        }}
      />
    ))}
    ```
  - **Status text crossfade** — the existing `<motion.p key={vs} initial/animate>` already
    handles this. Confirm `key={vs}` is present (it is) — no change needed.

  ### 7d — DashboardPage header with LiveActivityChart + EnergyRings

  Add to `page.tsx`:
  ```tsx
  import { LiveActivityChart } from '@/components/LiveActivityChart'
  ```

  In `DashboardPage`, before the `<div className="grid ...">` cards grid, add a header section:
  ```tsx
  <div className="mb-6 space-y-4">
    <motion.div
      initial={{ opacity: 0, y: 24 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
    >
      <LiveActivityChart />
    </motion.div>
    <motion.div
      initial={{ opacity: 0, y: 24 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, delay: 0.15 }}
      className="flex gap-4 flex-wrap"
    >
      <EnergyRing size={80} color="cyan"   value={99} label="UP"  sublabel="99.8%" speed="slow" />
      <EnergyRing size={80} color="violet" value={85} label="LAT" sublabel="15ms"  speed="medium" />
      <EnergyRing size={80} color="purple" value={100} label="AI" sublabel="READY" speed="slow" />
    </motion.div>
  </div>
  ```

  ### 7e — Dashboard cards grid entrance stagger

  Wrap the `sections.map(...)` output in the `DashboardPage` with index-based delay:
  ```tsx
  {sections.map((s, i) => (
    <motion.div
      key={s.id}
      initial={{ opacity: 0, y: 24 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: i * 0.08, duration: 0.35 }}
    >
      <DashboardCard ... />
    </motion.div>
  ))}
  ```
  Remove the `key` prop from `DashboardCard` itself since it moves to the wrapper `motion.div`.

  Files: `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\app\page.tsx`

  Verify: `npx tsc --noEmit` — zero errors.

---

- [ ] 8. **Upgrade `ChatInterface.tsx` — message entrance animations, sinusoidal typing indicator, shimmer send button, input glow, message hover glow**

  ### 8a — Message entrance animation
  The existing messages already have `initial={{opacity:0, y:12}}`. Upgrade to include `scale`:
  Replace `initial={{ opacity:0, y:12 }}` on the `motion.div` message wrapper with:
  ```tsx
  initial={{ opacity: 0, y: 20, scale: 0.95 }}
  animate={{ opacity: 1, y: 0, scale: 1 }}
  transition={{ duration: 0.25, ease: 'easeOut' }}
  ```

  ### 8b — Sinusoidal typing indicator
  The existing empty-content state renders 3 bounce dots:
  ```tsx
  {[0,1,2].map(i => (
    <span key={i} className="w-2 h-2 rounded-full bg-purple-400 animate-bounce"
      style={{ animationDelay:`${i*150}ms` }} />
  ))}
  ```
  Replace with a sinusoidal wave:
  ```tsx
  {[0,1,2].map(i => (
    <motion.span
      key={i}
      className="w-2 h-2 rounded-full bg-purple-400"
      animate={{ y: [0, -8, 0] }}
      transition={{
        repeat: Infinity,
        duration: 0.9,
        delay: i * 0.18,
        ease: [0.45, 0, 0.55, 1],  // sinusoidal approximation
      }}
    />
  ))}
  ```

  ### 8c — Input focus cyan glow
  The existing `glass-input` class already has `focus: border-color` and `box-shadow`.
  Augment the `<textarea>` element by adding:
  ```tsx
  className="w-full px-4 py-3 glass-input rounded-xl resize-none focus:outline-none
             text-white placeholder-slate-400 text-sm
             focus:shadow-[0_0_20px_rgba(6,182,212,0.25),0_0_40px_rgba(6,182,212,0.1)]
             transition-shadow duration-300"
  ```
  (Add `transition-shadow duration-300` and the extended focus shadow, keeping the rest intact.)

  ### 8d — Send button shimmer
  The send button already uses `btn-primary-aurora`. Add `animate-shimmer` to its className
  when it is enabled:
  ```tsx
  className={`p-3 rounded-xl transition-all ${
    (input.trim() || pendingImage) && !sending
      ? 'btn-primary-aurora bg-gradient-... animate-shimmer'
      : 'bg-slate-700/50 text-slate-500 cursor-not-allowed'
  }`}
  ```

  ### 8e — Message hover glow
  Add `whileHover={{ boxShadow: '0 0 20px rgba(6,182,212,0.12)' }}` to the inner message
  `<div>` (the rounded-2xl bubble). Since that is a plain `div`, convert it to `motion.div`:
  ```tsx
  <motion.div
    className={`max-w-2xl ${msg.role==='user' ? '...' : '...'} rounded-2xl p-4`}
    whileHover={{ boxShadow: msg.role === 'user'
      ? '0 0 20px rgba(6,182,212,0.15)'
      : '0 0 20px rgba(139,92,246,0.15)' }}
    transition={{ duration: 0.2 }}
  >
  ```

  ### 8f — Chat header entrance
  Wrap the existing `<div className="glass-card px-4 py-3 rounded-t-none ...">` header div
  with a `motion.div`:
  ```tsx
  <motion.div
    initial={{ opacity: 0, y: -12 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.3 }}
  >
    {/* existing header div */}
  </motion.div>
  ```

  Files: `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\ChatInterface.tsx`

  Verify: `npx tsc --noEmit` — zero errors.

---

- [ ] 9. **Integrate `EnergyRing` into `StatusIndicator.tsx`**

  Add import:
  ```tsx
  import { EnergyRing } from './EnergyRing'
  ```

  In the return JSX, alongside the existing icon and text, add a small EnergyRing.
  Determine `ringValue` and `ringColor` from status:
  - `connected` → `value=100, color='cyan'`
  - `connecting` → `value=50, color='violet'`
  - `disconnected` → `value=0, color='purple'`

  Append inside the wrapper div (after the existing `<span>` text):
  ```tsx
  <EnergyRing size={36} color={ringColor} value={ringValue} label="" speed="slow" />
  ```

  Files: `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\StatusIndicator.tsx`

  Verify: `npx tsc --noEmit` — zero errors.

---

- [ ] 10. **Add entrance animations to `EmergencyFinder.tsx` header; leave Leaflet map untouched**

  Read the first ~120 lines of `EmergencyFinder.tsx` to locate the top-level rendered JSX.
  The component already imports `motion` from framer-motion.

  - Identify the outermost wrapper div returned from `EmergencyFinder`.
  - Wrap the **header/control panel section** (category buttons, search, radius controls — everything
    above and outside the `<MapContainer>`) with:
    ```tsx
    <motion.div
      initial={{ opacity: 0, y: 24 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
    >
    ```
  - Add a pulsing red emergency indicator to the panel header. Locate the section heading
    (search for "Emergency" or "Location Finder" text in the component) and prepend:
    ```tsx
    <motion.div
      className="w-2 h-2 rounded-full bg-red-500 mr-2 inline-block"
      animate={{ scale: [1, 1.4, 1], opacity: [1, 0.6, 1] }}
      transition={{ repeat: Infinity, duration: 1.2 }}
    />
    ```
  - Do not touch any `MapContainer`, `TileLayer`, `Marker`, `Popup`, `Polyline`,
    or any event handler, state setter, or API call.

  Files: `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\EmergencyFinder.tsx`

  Verify: `npx tsc --noEmit` — zero errors. Confirm the map still renders by opening
  the Location Finder tab at `http://localhost:3000`.

---

## Digest

### Files touched (by step)

| File | Block / location | Test that covers it |
|---|---|---|
| `src/app/globals.css` | End of file — new keyframes, `@property`, `.glass-card-animated`, `.animate-*` utilities | Visual: `npm run dev` → check animated borders on DashboardCard |
| `tailwind.config.js` | `theme.extend.animation` and `theme.extend.keyframes` sections | `npx tsc --noEmit` |
| `src/components/AnimatedBackground.tsx` | New file — entire component | `npx tsc --noEmit`; visual at `localhost:3000` background |
| `src/app/layout.tsx` | Lines 44–47 — `<div className="aurora-bg">` block replaced with `<AnimatedBackground />` | `npx tsc --noEmit`; page loads without console errors |
| `src/components/EnergyRing.tsx` | New file — entire component | `npx tsc --noEmit`; visible in Dashboard/Voice tabs |
| `src/components/LiveActivityChart.tsx` | New file — entire component | `npx tsc --noEmit`; visible in Dashboard header with animated line |
| `src/app/page.tsx` | `DashboardCard` fn (motion values, tilt handlers, overlay); `Sidebar` nav map (layoutId indicator, shimmer span, logo glow, aside gradient); `VoiceAssistantPage` (idle rings, breathing class, EnergyRings, orbit particles); `DashboardPage` (header section with LiveActivityChart + EnergyRings, staggered card entrance) | `npx tsc --noEmit`; visual on all three pages |
| `src/components/ChatInterface.tsx` | Message `motion.div` initial/animate props (~line 400); typing indicator `[0,1,2].map` (~line 416); `<textarea>` className (~line 475); send `<button>` className (~line 490); message bubble `div` → `motion.div` (~line 408); chat header wrapper | `npx tsc --noEmit`; chat messages animate in |
| `src/components/StatusIndicator.tsx` | Return JSX — append `<EnergyRing>` after the text `<span>` | `npx tsc --noEmit` |
| `src/components/EmergencyFinder.tsx` | Top-level rendered JSX — wrap control panel with entrance motion.div; add pulsing red dot to header | `npx tsc --noEmit`; map tab still renders |

### Build / test commands
- **TypeScript check**: `npx tsc --noEmit` from `d:\ARVOS_AI_Assistant_MARK_I\frontend`
- **Dev server**: `npm run dev` from `d:\ARVOS_AI_Assistant_MARK_I\frontend`
- **Production build**: `npm run build` from `d:\ARVOS_AI_Assistant_MARK_I\frontend`

### What was verified during planning
- Framer Motion `10.16.4` is installed — `useMotionValue`, `useSpring`, `useTransform`, `layoutId`, `AnimatePresence` are all in scope.
- `AuroraBackground.tsx` already exists but only wraps the static CSS `.aurora-bg` div. The plan replaces its content in `layout.tsx` with the new `AnimatedBackground` component and leaves `AuroraBackground.tsx` in place (it becomes unused but removing it is out of scope).
- `globals.css` already has `aurora-1/2/3` and `float-particle` keyframes, but they drive only static CSS pseudo-elements with no canvas or particle JS. Steps 1–3 add the missing motion primitives.
- `page.tsx` `DashboardCard` already has `motion.div layout` and `whileHover={{ boxShadow }}` — step 7 replaces only the hover prop and adds the motion values; all `className`, `onClick`, `AnimatePresence` children stay.
- `ChatInterface.tsx` messages already have `initial={{opacity:0,y:12}}` — step 8 widens to `y:20, scale:0.95` and adds `transition`.
- `EmergencyFinder.tsx` already imports `motion, AnimatePresence` — no new imports needed for step 10.
- `@property` CSS rule is supported in Chromium-based browsers (Chrome 85+, Edge 85+). The `conic-gradient` border technique requires it; Safari fallback is a static border (acceptable degradation, not a functionality break).
- No new npm packages are installed across all steps.
