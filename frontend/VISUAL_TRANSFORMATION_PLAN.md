# ARVOS Visual Transformation — Implementation Plan

## Overview

**Stack:** Next.js 13 (App Router), TypeScript, Tailwind CSS, Framer Motion.  
**Key constraint:** Touch zero logic, state, props, event handlers, or API calls. Pure CSS class and style changes only. `ArvosLogo.tsx` is untouched. `next.config.js` is untouched.  
**Implementation order:** globals.css → tailwind.config.js → new utility components → layout.tsx → page.tsx → all components.  

---

## Implementation Steps

---

- [ ] 1. **Extend `globals.css`: add all new keyframes, CSS variables, and utility classes**

   Replace `app-shell-bg` and add the full aurora/particle/glassmorphism system. This is the foundation everything else builds on. No existing keyframes are removed — only added to.

   **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\app\globals.css`

   **Changes (append after the last line of the existing file; also modify listed existing selectors):**

   ### A. Update `:root` custom properties (inside the existing `:root` block)
   ```css
   /* Add to the existing :root block */
   --bg-deep:   #020817;
   --bg-mid:    #0a0f1e;
   --cyan:      #06b6d4;
   --violet:    #8b5cf6;
   --purple:    #a855f7;
   --neon-cyan: rgba(6,182,212,0.15);
   --neon-glow: rgba(6,182,212,0.2);
   ```

   ### B. Replace `.app-shell-bg` selector with the deep midnight background
   Current value: `background: linear-gradient(to bottom right, #0f172a, #4c1d95 40%, #0f172a)`  
   New value:
   ```css
   .app-shell-bg {
     background: linear-gradient(135deg, #020817 0%, #050d1a 50%, #0a0f1e 100%);
     min-height: 100vh;
     position: relative;
     overflow: hidden;
   }
   ```

   ### C. Add new keyframes (new `@layer components` or bare block at end of file)
   ```css
   @keyframes aurora-flow {
     0%   { transform: translate(0%, 0%) rotate(0deg) scale(1); opacity: 0.4; }
     33%  { transform: translate(3%, -2%) rotate(3deg) scale(1.05); opacity: 0.5; }
     66%  { transform: translate(-2%, 3%) rotate(-2deg) scale(0.98); opacity: 0.35; }
     100% { transform: translate(0%, 0%) rotate(0deg) scale(1); opacity: 0.4; }
   }
   @keyframes aurora-flow-2 {
     0%   { transform: translate(0%, 0%) rotate(0deg) scale(1.1); opacity: 0.3; }
     40%  { transform: translate(-4%, 2%) rotate(-4deg) scale(1.0); opacity: 0.45; }
     80%  { transform: translate(2%, -3%) rotate(2deg) scale(1.15); opacity: 0.25; }
     100% { transform: translate(0%, 0%) rotate(0deg) scale(1.1); opacity: 0.3; }
   }
   @keyframes aurora-flow-3 {
     0%   { transform: translate(0%, 0%) rotate(0deg) scale(0.95); opacity: 0.25; }
     50%  { transform: translate(4%, 4%) rotate(5deg) scale(1.05); opacity: 0.4; }
     100% { transform: translate(0%, 0%) rotate(0deg) scale(0.95); opacity: 0.25; }
   }
   @keyframes particle-drift {
     0%   { transform: translateY(0px) translateX(0px); opacity: 0; }
     10%  { opacity: 0.3; }
     90%  { opacity: 0.3; }
     100% { transform: translateY(-120px) translateX(30px); opacity: 0; }
   }
   @keyframes particle-drift-2 {
     0%   { transform: translateY(0px) translateX(0px); opacity: 0; }
     15%  { opacity: 0.25; }
     85%  { opacity: 0.25; }
     100% { transform: translateY(-80px) translateX(-40px); opacity: 0; }
   }
   @keyframes neon-pulse-cyan {
     0%, 100% { box-shadow: 0 0 8px rgba(6,182,212,0.4), 0 0 20px rgba(6,182,212,0.2); }
     50%       { box-shadow: 0 0 16px rgba(6,182,212,0.7), 0 0 35px rgba(6,182,212,0.35); }
   }
   @keyframes neon-dot-pulse {
     0%, 100% {
       box-shadow: 0 0 4px rgba(6,182,212,0.8), 0 0 10px rgba(6,182,212,0.4);
       transform: scale(1);
     }
     50% {
       box-shadow: 0 0 8px rgba(6,182,212,1), 0 0 20px rgba(6,182,212,0.6);
       transform: scale(1.3);
     }
   }
   @keyframes fadeInUp {
     from { opacity: 0; transform: translateY(16px); }
     to   { opacity: 1; transform: translateY(0); }
   }
   @keyframes aurora-rotate {
     from { transform: rotate(0deg); }
     to   { transform: rotate(360deg); }
   }
   @keyframes voice-ring-expand {
     0%   { transform: scale(1); opacity: 0.6; }
     100% { transform: scale(2.2); opacity: 0; }
   }
   ```

   ### D. Add new utility classes (append to file)
   ```css
   /* ── Aurora background layers ───────────────────────── */
   .aurora-layer {
     position: absolute;
     border-radius: 50%;
     filter: blur(80px);
     pointer-events: none;
     will-change: transform, opacity;
   }
   .aurora-cyan {
     background: radial-gradient(ellipse, rgba(6,182,212,0.35) 0%, transparent 70%);
     width: 70vw; height: 60vh;
     top: -15%; left: -10%;
     animation: aurora-flow 28s ease-in-out infinite;
   }
   .aurora-violet {
     background: radial-gradient(ellipse, rgba(139,92,246,0.3) 0%, transparent 70%);
     width: 65vw; height: 65vh;
     top: 20%; right: -15%;
     animation: aurora-flow-2 34s ease-in-out infinite;
   }
   .aurora-purple {
     background: radial-gradient(ellipse, rgba(168,85,247,0.2) 0%, transparent 70%);
     width: 50vw; height: 50vh;
     bottom: -10%; left: 20%;
     animation: aurora-flow-3 40s ease-in-out infinite;
   }

   /* ── Particle layer ──────────────────────────────────── */
   .particle {
     position: absolute;
     width: 2px; height: 2px;
     border-radius: 50%;
     background: rgba(6,182,212,0.4);
     pointer-events: none;
   }
   .particle:nth-child(1)  { left: 10%; top: 90%; animation: particle-drift   22s linear infinite 0s; }
   .particle:nth-child(2)  { left: 25%; top: 85%; animation: particle-drift-2 28s linear infinite 2s; }
   .particle:nth-child(3)  { left: 40%; top: 95%; animation: particle-drift   35s linear infinite 5s; }
   .particle:nth-child(4)  { left: 55%; top: 80%; animation: particle-drift-2 20s linear infinite 1s; }
   .particle:nth-child(5)  { left: 70%; top: 92%; animation: particle-drift   30s linear infinite 7s; }
   .particle:nth-child(6)  { left: 85%; top: 88%; animation: particle-drift-2 25s linear infinite 3s; }
   .particle:nth-child(7)  { left: 15%; top: 70%; animation: particle-drift   18s linear infinite 9s; }
   .particle:nth-child(8)  { left: 60%; top: 75%; animation: particle-drift-2 32s linear infinite 4s; }
   .particle:nth-child(9)  { left: 80%; top: 60%; animation: particle-drift   24s linear infinite 6s; }
   .particle:nth-child(10) { left: 35%; top: 65%; animation: particle-drift-2 29s linear infinite 11s; }

   /* ── Glass card system ───────────────────────────────── */
   .glass-card {
     background: rgba(255,255,255,0.03);
     backdrop-filter: blur(16px);
     -webkit-backdrop-filter: blur(16px);
     border: 1px solid rgba(6,182,212,0.15);
     border-radius: 1rem;
     box-shadow: 0 4px 24px rgba(0,0,0,0.3), 0 0 1px rgba(6,182,212,0.1);
     transition: all 0.3s ease;
   }
   .glass-card:hover {
     transform: translateY(-2px);
     border-color: rgba(6,182,212,0.3);
     box-shadow: 0 8px 32px rgba(0,0,0,0.4), 0 0 20px rgba(6,182,212,0.12);
   }

   /* Override existing glass-morphism to match new system */
   .glass-morphism {
     background: rgba(255,255,255,0.03) !important;
     backdrop-filter: blur(16px) !important;
     -webkit-backdrop-filter: blur(16px) !important;
     border: 1px solid rgba(6,182,212,0.15) !important;
     border-radius: 0.75rem;
     box-shadow: 0 4px 24px rgba(0,0,0,0.3), 0 0 1px rgba(6,182,212,0.1) !important;
   }

   /* ── Gradient heading text ───────────────────────────── */
   .heading-gradient {
     background: linear-gradient(135deg, #ffffff 0%, #06b6d4 100%);
     -webkit-background-clip: text;
     -webkit-text-fill-color: transparent;
     background-clip: text;
   }

   /* ── Primary button ──────────────────────────────────── */
   .btn-primary {
     background: linear-gradient(135deg, #06b6d4 0%, #8b5cf6 100%);
     color: white;
     transition: all 0.3s ease;
   }
   .btn-primary:hover {
     filter: brightness(1.15);
     box-shadow: 0 0 20px rgba(6,182,212,0.4), 0 0 40px rgba(139,92,246,0.2);
     transform: translateY(-1px);
   }

   /* ── Neon status dot ─────────────────────────────────── */
   .neon-dot {
     width: 8px; height: 8px;
     border-radius: 50%;
     background: #06b6d4;
     animation: neon-dot-pulse 2s ease-in-out infinite;
   }
   .neon-dot-green {
     background: #10b981;
     animation: neon-dot-pulse 2s ease-in-out infinite;
     box-shadow: 0 0 6px rgba(16,185,129,0.8);
   }

   /* ── Custom scrollbar ────────────────────────────────── */
   ::-webkit-scrollbar { width: 4px; height: 4px; }
   ::-webkit-scrollbar-track { background: transparent; }
   ::-webkit-scrollbar-thumb {
     background: rgba(6,182,212,0.3);
     border-radius: 2px;
   }
   ::-webkit-scrollbar-thumb:hover { background: rgba(6,182,212,0.6); }

   /* ── Entrance animation ──────────────────────────────── */
   .fade-in-up { animation: fadeInUp 0.5s ease both; }

   /* ── Input focus ─────────────────────────────────────── */
   .input-neon {
     background: rgba(255,255,255,0.05);
     border: 1px solid rgba(255,255,255,0.1);
     color: white;
     transition: all 0.3s;
   }
   .input-neon:focus {
     outline: none;
     border-color: rgba(6,182,212,0.5);
     box-shadow: 0 0 15px rgba(6,182,212,0.15);
   }
   .input-neon::placeholder { color: rgba(255,255,255,0.3); }

   /* ── Voice ring animation ────────────────────────────── */
   .voice-ring {
     position: absolute;
     border-radius: 50%;
     border: 1px solid rgba(6,182,212,0.4);
     animation: voice-ring-expand 1.8s ease-out infinite;
     pointer-events: none;
   }

   /* ── Sidebar nav active indicator ───────────────────── */
   .nav-active {
     background: linear-gradient(90deg, rgba(6,182,212,0.15), rgba(139,92,246,0.1));
     border: 1px solid rgba(6,182,212,0.25);
     border-left: 3px solid #06b6d4 !important;
     color: #06b6d4;
   }

   /* ── Light mode: keep legible ────────────────────────── */
   html:not(.dark) .aurora-layer { display: none; }
   html:not(.dark) .particle     { display: none; }
   html:not(.dark) .glass-card, html:not(.dark) .glass-morphism {
     background: rgba(255,255,255,0.8) !important;
     border-color: rgba(139,92,246,0.25) !important;
   }
   ```

   **Verify:** `cd d:\ARVOS_AI_Assistant_MARK_I\frontend && npm run build` — build passes without CSS errors.

---

- [ ] 2. **Extend `tailwind.config.js`: add new colors, animation utilities, keyframes**

   Add the new color tokens and animation names so Tailwind-class-based styling in components can reference them. Keep all existing config intact.

   **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\tailwind.config.js`

   **Changes inside `theme.extend`:**

   ```js
   // Add to colors:
   neon: {
     cyan:   '#06b6d4',
     violet: '#8b5cf6',
     purple: '#a855f7',
   },
   midnight: {
     900: '#020817',
     800: '#050d1a',
     700: '#0a0f1e',
     600: '#0d1526',
   },

   // Add to animation:
   'aurora':         'aurora-flow 28s ease-in-out infinite',
   'aurora-2':       'aurora-flow-2 34s ease-in-out infinite',
   'aurora-3':       'aurora-flow-3 40s ease-in-out infinite',
   'neon-pulse':     'neon-pulse-cyan 2s ease-in-out infinite',
   'fade-in-up':     'fadeInUp 0.5s ease both',
   'voice-ring':     'voice-ring-expand 1.8s ease-out infinite',
   'particle-drift': 'particle-drift 22s linear infinite',

   // Add to keyframes:
   'aurora-flow': {
     '0%':   { transform: 'translate(0%,0%) rotate(0deg) scale(1)', opacity: '0.4' },
     '33%':  { transform: 'translate(3%,-2%) rotate(3deg) scale(1.05)', opacity: '0.5' },
     '66%':  { transform: 'translate(-2%,3%) rotate(-2deg) scale(0.98)', opacity: '0.35' },
     '100%': { transform: 'translate(0%,0%) rotate(0deg) scale(1)', opacity: '0.4' },
   },
   'aurora-flow-2': {
     '0%':   { transform: 'translate(0%,0%) rotate(0deg) scale(1.1)', opacity: '0.3' },
     '40%':  { transform: 'translate(-4%,2%) rotate(-4deg) scale(1.0)', opacity: '0.45' },
     '80%':  { transform: 'translate(2%,-3%) rotate(2deg) scale(1.15)', opacity: '0.25' },
     '100%': { transform: 'translate(0%,0%) rotate(0deg) scale(1.1)', opacity: '0.3' },
   },
   'aurora-flow-3': {
     '0%':   { transform: 'translate(0%,0%) rotate(0deg) scale(0.95)', opacity: '0.25' },
     '50%':  { transform: 'translate(4%,4%) rotate(5deg) scale(1.05)', opacity: '0.4' },
     '100%': { transform: 'translate(0%,0%) rotate(0deg) scale(0.95)', opacity: '0.25' },
   },
   'fadeInUp': {
     'from': { opacity: '0', transform: 'translateY(16px)' },
     'to':   { opacity: '1', transform: 'translateY(0)' },
   },
   'neon-pulse-cyan': {
     '0%,100%': { boxShadow: '0 0 8px rgba(6,182,212,0.4), 0 0 20px rgba(6,182,212,0.2)' },
     '50%':     { boxShadow: '0 0 16px rgba(6,182,212,0.7), 0 0 35px rgba(6,182,212,0.35)' },
   },
   'neon-dot-pulse': {
     '0%,100%': { boxShadow: '0 0 4px rgba(6,182,212,0.8), 0 0 10px rgba(6,182,212,0.4)', transform: 'scale(1)' },
     '50%':     { boxShadow: '0 0 8px rgba(6,182,212,1), 0 0 20px rgba(6,182,212,0.6)', transform: 'scale(1.3)' },
   },
   'voice-ring-expand': {
     '0%':   { transform: 'scale(1)', opacity: '0.6' },
     '100%': { transform: 'scale(2.2)', opacity: '0' },
   },
   ```

   **Verify:** `npm run build` — no Tailwind compile errors.

---

- [ ] 3. **Create `AuroraBackground.tsx`**: a purely presentational layer rendered once in `layout.tsx`

   **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\AuroraBackground.tsx` *(new file)*

   **Content:**
   ```tsx
   export function AuroraBackground() {
     return (
       <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden" aria-hidden="true">
         {/* Aurora blobs */}
         <div className="aurora-layer aurora-cyan" />
         <div className="aurora-layer aurora-violet" />
         <div className="aurora-layer aurora-purple" />
         {/* Particle dots */}
         {Array.from({ length: 10 }).map((_, i) => (
           <div key={i} className="particle" />
         ))}
       </div>
     )
   }
   ```

   This component is `'use client'`-free — it's static markup; the CSS handles all animation.

   **Verify:** File exists, `npm run build` passes.

---

- [ ] 4. **Modify `layout.tsx`**: inject `AuroraBackground` inside `app-shell-bg`

   **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\app\layout.tsx`

   **Changes:**

   a. Add import at top: `import { AuroraBackground } from '@/components/AuroraBackground'`

   b. Inside the `<div className="app-shell-bg min-h-screen">` wrapper, insert `<AuroraBackground />` as the **first child** so it renders beneath all app content:
   ```tsx
   <div className="app-shell-bg min-h-screen">
     <AuroraBackground />
     {children}
   </div>
   ```

   c. The `z-0` on `AuroraBackground` ensures it stays behind content (`z-10`+). No other changes to layout.

   **Verify:** Dev server renders aurora blobs behind UI without layout shifts.

---

- [ ] 5. **Modify `page.tsx`**: restyle the outer shell, `Sidebar`, `Header`, `DashboardCard`, and voice orb rings

   **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\app\page.tsx`

   ### A. `Home` root div
   Current:
   ```
   className="min-h-screen bg-slate-950 text-slate-100 font-sans overflow-hidden"
   ```
   New:
   ```
   className="min-h-screen text-slate-100 font-sans overflow-hidden relative z-10"
   ```
   (Remove `bg-slate-950` — the aurora background already provides the base color.)

   ### B. `Sidebar` — `motion.aside` className
   Current:
   ```
   className="fixed md:relative z-50 h-full bg-slate-900/90 backdrop-blur-2xl border-r border-slate-800/50 flex flex-col shadow-2xl"
   ```
   New:
   ```
   className="fixed md:relative z-50 h-full bg-white/[0.03] backdrop-blur-2xl border-r border-cyan-500/15 flex flex-col shadow-2xl"
   ```

   ### C. `Sidebar` — logo wrapper border
   Current sidebar top div:
   ```
   className="p-6 border-b border-slate-800/50"
   ```
   New:
   ```
   className="p-6 border-b border-cyan-500/10"
   ```

   ### D. `Sidebar` — nav `<nav>` area: active nav item className
   Current active state:
   ```
   'bg-gradient-to-r from-indigo-600/20 via-purple-600/20 to-pink-600/20 text-indigo-400 border border-indigo-500/30'
   ```
   New:
   ```
   'nav-active text-cyan-400'
   ```
   Current inactive hover state:
   ```
   'text-slate-400 hover:bg-slate-800 hover:text-white'
   ```
   New:
   ```
   'text-slate-400 hover:bg-white/5 hover:text-cyan-300 transition-all duration-300'
   ```

   ### E. `Sidebar` — active indicator dot (the small pulsing `motion.div` after label)
   Current:
   ```
   className="ml-auto w-1.5 h-1.5 rounded-full bg-indigo-400"
   ```
   New:
   ```
   className="ml-auto neon-dot"
   ```
   Remove the `animate` / `transition` Framer Motion props from that specific `motion.div` — the CSS animation handles it.

   ### F. `Sidebar` bottom border
   Current:
   ```
   className="p-4 border-t border-slate-800/50"
   ```
   New:
   ```
   className="p-4 border-t border-cyan-500/10"
   ```

   ### G. `Header` — main element
   Current:
   ```
   className="h-16 bg-slate-900/50 backdrop-blur-2xl border-b border-slate-800/50 flex items-center px-6 z-30"
   ```
   New:
   ```
   className="h-16 bg-white/[0.02] backdrop-blur-2xl border-b border-cyan-500/10 flex items-center px-6 z-30"
   ```

   ### H. `Header` — title gradient
   Current:
   ```
   className="text-lg font-semibold bg-gradient-to-r from-indigo-400 to-purple-400 bg-clip-text text-transparent flex-1"
   ```
   New:
   ```
   className="text-lg font-semibold heading-gradient flex-1"
   ```

   ### I. `DashboardCard` — base className
   Current:
   ```
   className={`glass-morphism rounded-2xl overflow-hidden border border-slate-700/30 transition-all duration-300 ${isExpanded?'lg:col-span-3':''}`}
   ```
   New (keep `glass-morphism` for the core glass style, add hover):
   ```
   className={`glass-morphism rounded-2xl overflow-hidden transition-all duration-300 hover:-translate-y-0.5 ${isExpanded?'lg:col-span-3':''}`}
   ```

   ### J. `DashboardCard` — `whileHover` prop on `motion.div`
   Current:
   ```
   whileHover={{ boxShadow:'0 0 30px rgba(99,102,241,0.2)' }}
   ```
   New:
   ```
   whileHover={{ boxShadow:'0 0 30px rgba(6,182,212,0.18), 0 0 60px rgba(139,92,246,0.1)' }}
   ```

   ### K. `DashboardCard` button hover background
   Current:
   ```
   className="w-full px-6 py-5 flex items-center justify-between hover:bg-slate-800/30 transition-colors group"
   ```
   New:
   ```
   className="w-full px-6 py-5 flex items-center justify-between hover:bg-white/5 transition-colors group"
   ```

   ### L. `DashboardCard` expanded content border
   Current:
   ```
   className="p-6 pt-0 border-t border-slate-800"
   ```
   New:
   ```
   className="p-6 pt-0 border-t border-cyan-500/10"
   ```

   ### M. `VoiceAssistantPage` — voice orb pulse rings
   The three `motion.div` rings around the orb. Currently:
   ```
   className="absolute rounded-full border border-indigo-500/20"
   ```
   New:
   ```
   className="absolute rounded-full border border-cyan-500/25"
   ```
   The `animate` and `transition` props on these rings remain unchanged.

   ### N. `VoiceAssistantPage` — voice orb button gradient states
   Update VSState color mapping:
   - `idle`: `bg-gradient-to-br from-cyan-500 via-violet-600 to-purple-700 hover:scale-105 shadow-cyan-500/30`
   - `listening`: keep `bg-gradient-to-br from-red-500 via-orange-500 to-amber-400 shadow-orange-500/40`
   - `thinking`: `bg-gradient-to-br from-violet-600 via-cyan-600 to-indigo-700 shadow-violet-500/40`
   - `speaking`: keep `bg-gradient-to-br from-green-500 via-emerald-500 to-teal-500 shadow-green-500/40`

   ### O. `VoiceAssistantPage` — status text
   - `idle`: `text-slate-400` (keep)
   - `listening`: `text-cyan-300` (was `text-orange-300`)
   - `thinking`: `text-violet-300` (was `text-indigo-300`)
   - `speaking`: keep `text-green-300`

   ### P. Quick commands card
   Current button className:
   ```
   "px-3 py-2 text-xs text-slate-300 bg-slate-800/60 hover:bg-slate-700/60 border border-slate-700/50 hover:border-indigo-500/30 rounded-xl transition-all disabled:opacity-40 text-left leading-relaxed"
   ```
   New:
   ```
   "px-3 py-2 text-xs text-slate-300 bg-white/5 hover:bg-white/8 border border-white/10 hover:border-cyan-500/30 rounded-xl transition-all disabled:opacity-40 text-left leading-relaxed"
   ```

   ### Q. Toolbar buttons (History, Controls, Clear)
   Current:
   ```
   "flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-800/50 hover:bg-slate-800 border border-slate-700/50 text-slate-400 hover:text-white text-sm transition-all"
   ```
   New:
   ```
   "flex items-center gap-2 px-4 py-2 rounded-xl bg-white/5 hover:bg-white/8 border border-cyan-500/15 hover:border-cyan-500/35 text-slate-400 hover:text-cyan-300 text-sm transition-all duration-300"
   ```

   ### R. History conversation bubbles
   User bubble — current: `'bg-indigo-600/20 text-indigo-100 border border-indigo-500/25'`  
   New: `'bg-cyan-500/15 text-cyan-100 border border-cyan-500/25'`

   AI bubble — current: `'bg-slate-800/60 text-slate-200 border border-slate-700/50'`  
   New: `'bg-purple-500/10 text-slate-200 border border-purple-500/20'`

   **Verify:** `npm run dev` — all four tabs (chat, voice, dashboard, emergency) render, sidebar collapses correctly, voice orb pulse rings show cyan, dashboard cards hover-lift.

---

- [ ] 6. **Modify `StatusIndicator.tsx`**: replace connected dot with animated neon cyan dot

   **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\StatusIndicator.tsx`

   ### A. Connected state: replace `CheckCircleIcon` area dot
   Current `connected` branch inner `motion.div`:
   ```tsx
   <motion.div
     className="absolute inset-0 rounded-full bg-green-400"
     animate={{ scale: [1, 0, 1] }}
     transition={{ duration: 2, repeat: Infinity }}
   />
   ```
   New (plain HTML, no Framer Motion — CSS handles animation):
   ```tsx
   <span className="neon-dot-green absolute inset-0 rounded-full" />
   ```

   ### B. Main container className — connected state
   Current (from `getStatusConfig`): `bgColor: 'bg-green-600/20'`, `borderColor: 'border-green-500/30'`  
   New: `bgColor: 'bg-cyan-600/10'`, `borderColor: 'border-cyan-500/20'`

   ### C. Connected text color
   Current: `color: 'text-green-400'`  
   New: `color: 'text-cyan-400'`

   The icon for connected can remain `CheckCircleIcon`, just recolored to `text-cyan-400`.

   **Verify:** Sidebar bottom status shows cyan animated glow dot when status = 'connected'.

---

- [ ] 7. **Modify `ChatInterface.tsx`**: upgrade message bubbles, input bar, header

   **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\ChatInterface.tsx`

   ### A. Chat history sidebar border (ChatHistory component wrapper)
   The `motion.div` wrapping `ChatHistory` — no className to change here as it's just an `overflow-hidden flex-shrink-0` wrapper. Leave untouched.

   ### B. Main panel header
   Current:
   ```
   className="glass-morphism px-4 py-3 rounded-t-none border-b border-slate-700/50 flex items-center justify-between flex-shrink-0"
   ```
   New:
   ```
   className="glass-morphism px-4 py-3 rounded-t-none border-b border-cyan-500/10 flex items-center justify-between flex-shrink-0"
   ```

   ### C. Chat title gradient
   Current: `className="text-sm font-semibold gradient-text"`  
   Keep `gradient-text` — `.gradient-text` already resolves to multi-color. No change needed here since it's already defined. (The `gradient-text` class in globals.css produces a colored gradient — this is acceptable; leave it as-is.)

   ### D. Mode selector buttons
   Active:
   ```
   'bg-indigo-600/30 text-indigo-300 border border-indigo-500/40'
   ```
   New:
   ```
   'bg-cyan-500/15 text-cyan-300 border border-cyan-500/35'
   ```

   ### E. User message bubble
   Current:
   ```
   className={`max-w-2xl ${ msg.role==='user' ? 'bg-gradient-to-r from-blue-600 to-purple-600' : 'bg-slate-800/60 border border-slate-700/50' } rounded-2xl p-4`}
   ```
   New:
   ```
   className={`max-w-2xl ${
     msg.role==='user'
       ? 'bg-gradient-to-r from-cyan-600/80 to-violet-600/80 border border-cyan-500/25'
       : 'bg-purple-500/8 border border-purple-500/20'
   } rounded-2xl p-4 backdrop-blur-sm`}
   ```

   ### F. User avatar dot
   Current: `'bg-white/20'`  
   New: `'bg-cyan-500/30'`

   ### G. Input textarea
   Current:
   ```
   className="w-full px-4 py-3 bg-slate-800/50 border border-slate-600/50 rounded-xl resize-none focus:outline-none focus:ring-2 focus:ring-purple-500 text-white placeholder-slate-400 text-sm"
   ```
   New:
   ```
   className="w-full px-4 py-3 input-neon rounded-xl resize-none focus:outline-none text-white text-sm"
   ```

   ### H. Input bar container
   Current:
   ```
   className="glass-morphism px-4 py-3 border-t border-slate-700/50 flex-shrink-0"
   ```
   New:
   ```
   className="glass-morphism px-4 py-3 border-t border-cyan-500/10 flex-shrink-0"
   ```

   ### I. Send/action buttons
   The send button active state: change `bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500` → `btn-primary` class. Keep disabled state unchanged.

   The file/image panel toggle buttons: change `bg-indigo-600/30 text-indigo-300 border border-indigo-500/30` active state → `bg-cyan-500/15 text-cyan-300 border border-cyan-500/35`.

   **Verify:** Chat renders user messages in cyan tint, AI messages in purple tint; input has neon focus ring.

---

- [ ] 8. **Modify `WeatherWidget.tsx`**: upgrade to glassmorphism panels, neon search button, cyan accents

   **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\WeatherWidget.tsx`

   ### A. Search bar container
   Current: `className="glass-morphism p-6 rounded-xl"`  
   New: `className="glass-card p-6 rounded-xl"` (glass-card has the hover-lift and cyan border; glass-morphism also works since it's being overridden)

   ### B. Search input
   Current: `className="w-full pl-10 pr-4 py-3 bg-slate-800/50 border border-slate-600/50 rounded-xl focus:outline-none focus:ring-2 focus:ring-purple-500 text-white placeholder-slate-400"`  
   New: `className="w-full pl-10 pr-4 py-3 input-neon rounded-xl"`

   ### C. Search button
   Current: `className="px-6 py-3 bg-gradient-to-r from-blue-600 to-purple-600 rounded-xl hover:from-blue-700 hover:to-purple-700 transition-all font-semibold disabled:opacity-50"`  
   New: `className="px-6 py-3 btn-primary rounded-xl font-semibold disabled:opacity-50"`

   ### D. Temperature display gradient
   Current: `className="text-4xl font-bold gradient-text"`  
   New: `className="text-4xl font-bold heading-gradient"`

   ### E. Stat cells (Humidity/Wind/Visibility/UV)
   Current: `className="bg-slate-800/50 p-4 rounded-lg"`  
   New: `className="bg-white/5 border border-cyan-500/10 p-4 rounded-lg hover:border-cyan-500/25 transition-all"`

   ### F. Forecast day rows
   Current: `className="bg-slate-800/50 p-4 rounded-lg flex items-center justify-between hover:bg-slate-700/50 transition-colors"`  
   New: `className="bg-white/5 border border-cyan-500/10 p-4 rounded-lg flex items-center justify-between hover:bg-white/8 hover:border-cyan-500/25 transition-all duration-300"`

   **Verify:** Weather widget renders with cyan-bordered cards; stat cells glow on hover.

---

- [ ] 9. **Modify `NewsWidget.tsx`**: glassmorphism panels, article hover glow, cyan accent category chips

   **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\NewsWidget.tsx`

   ### A. Top search/category container
   Current: `className="glass-morphism p-5 rounded-xl"`  
   No change needed — `glass-morphism` override in globals.css handles it.

   ### B. Search input
   Same `bg-slate-800/50 border border-slate-600/50 ... focus:ring-purple-500` pattern.  
   New: `className="w-full pl-9 pr-4 py-2.5 input-neon rounded-xl ... text-sm"`

   ### C. Search/Refresh buttons
   Current: `className="px-4 py-2.5 bg-gradient-to-r from-blue-600 to-purple-600 rounded-xl ... font-semibold text-white text-sm disabled:opacity-50 ..."`  
   New: `className="px-4 py-2.5 btn-primary rounded-xl font-semibold text-white text-sm disabled:opacity-50 flex items-center gap-1.5"`

   ### D. Active category chip
   Current active: `'bg-purple-600/20 text-purple-400 border border-purple-500/30'`  
   New: `'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'`

   ### E. Article list item
   Current selected: `'bg-purple-900/30 ring-1 ring-purple-500/50'`  
   New: `'bg-cyan-500/10 ring-1 ring-cyan-500/40'`

   Current default: `'bg-slate-800/50 hover:bg-slate-700/50'`  
   New: `'bg-white/5 hover:bg-white/8 hover:border hover:border-cyan-500/20 transition-all duration-300'`

   ### F. Article preview fallback image
   Current: `className="w-full h-32 bg-gradient-to-br from-purple-600/20 to-pink-600/20 rounded-lg mb-4 flex items-center justify-center"`  
   New: `className="w-full h-32 bg-gradient-to-br from-cyan-600/10 to-violet-600/15 rounded-lg mb-4 flex items-center justify-center border border-cyan-500/15"`

   ### G. Read Article button
   Current: `className="flex items-center gap-2 px-4 py-2 bg-gradient-to-r from-blue-600 to-purple-600 rounded-lg text-white text-sm hover:from-blue-700 hover:to-purple-700 transition-all"`  
   New: `className="flex items-center gap-2 px-4 py-2 btn-primary rounded-lg text-white text-sm"`

   **Verify:** News articles have cyan-tinted hover; selected article glows cyan.

---

- [ ] 10. **Modify `SettingsPanel.tsx`**: glassmorphism sections, neon section headers, cyan active states

    **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\SettingsPanel.tsx`

    ### A. Active section tab
    Current: `'bg-purple-600/20 text-purple-400 border border-purple-500/30'`  
    New: `'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'`

    ### B. Section headings (the `h4` with `text-purple-300`)
    Current: `className="text-lg font-semibold text-purple-300 mb-4"`  
    New: `className="text-lg font-semibold heading-gradient mb-4"`

    ### C. All inputs/selects inside the settings content
    Every `bg-slate-800/50 border border-slate-600/50 rounded-lg focus:ring-purple-500` pattern →  
    New: `input-neon rounded-lg` (add size/padding classes back as needed, only change bg/border/focus classes)

    ### D. Toggle buttons — active state
    Current: `bg-purple-600`  
    New: `bg-gradient-to-r from-cyan-500 to-violet-600`

    ### E. Reset confirm modal background
    Current: `className="bg-slate-900 border border-slate-700 rounded-2xl p-6 max-w-sm w-full mx-4 shadow-2xl"`  
    New: `className="glass-morphism rounded-2xl p-6 max-w-sm w-full mx-4 shadow-2xl"`

    **Verify:** Settings panel tabs highlight in cyan; toggles show cyan-to-violet gradient when on.

---

- [ ] 11. **Modify `AuthModal.tsx`**: centered glass card, aurora glow backdrop, premium neon header

    **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\AuthModal.tsx`

    ### A. Outer overlay
    Current: `className="fixed inset-0 z-[100] flex items-center justify-center bg-black/80 backdrop-blur-sm p-4"`  
    New: `className="fixed inset-0 z-[100] flex items-center justify-center bg-midnight-900/85 backdrop-blur-md p-4"`

    ### B. Modal card — the main `motion.div`
    Current: `className="glass-morphism w-full max-w-md rounded-3xl overflow-hidden shadow-2xl"`  
    New: `className="glass-morphism w-full max-w-md rounded-3xl overflow-hidden shadow-2xl ring-1 ring-cyan-500/20"`

    ### C. Modal header border
    Current: `className="flex items-center justify-between px-6 py-4 border-b border-slate-700/50"`  
    New: `className="flex items-center justify-between px-6 py-4 border-b border-cyan-500/15"`

    ### D. All form inputs in auth forms (email, password, name fields)
    Every `w-full p...` input with `bg-slate-800/50 border border-slate-700 ... focus:ring-purple-500` →  
    New: `input-neon` with existing size/padding classes preserved.

    ### E. Primary submit buttons (Sign In, Create Account)
    Current: `className="w-full py-3 bg-gradient-to-r from-purple-600 to-indigo-600 ... rounded-xl font-semibold ..."`  
    New: `className="w-full py-3 btn-primary rounded-xl font-semibold ..."`

    ### F. Mode switch text buttons
    Current: `text-purple-400`  
    New: `text-cyan-400`

    **Verify:** Auth modal appears with glass card, cyan ring, neon submit button.

---

- [ ] 12. **Modify `MemoryPanel.tsx`**: glass card with aurora tint, cyan memory item borders

    **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\MemoryPanel.tsx`

    ### A. Add Memory button
    Current: `className="px-4 py-3 bg-gradient-to-r from-blue-600 to-purple-600 rounded-xl hover:from-blue-700 hover:to-purple-700 transition-all font-semibold flex items-center gap-2"`  
    New: `className="px-4 py-3 btn-primary rounded-xl font-semibold flex items-center gap-2"`

    ### B. Memory item card
    Current: `className="bg-slate-800/50 rounded-lg p-4"`  
    New: `className="bg-white/5 border border-cyan-500/10 rounded-lg p-4 hover:border-cyan-500/25 transition-all duration-300"`

    ### C. Search input
    Current: `bg-slate-800/50 border border-slate-600/50 ... focus:ring-purple-500` pattern →  
    New: `input-neon`

    ### D. Category filter active button
    Current: `'bg-purple-600/20 text-purple-400 border border-purple-500/30'`  
    New: `'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'`

    ### E. All form inputs in Add/Edit memory forms
    Same `input-neon` replacement for the key/value/category fields.

    **Verify:** Memory items render with thin cyan border glow on hover.

---

- [ ] 13. **Modify `ImageGeneratorPanel.tsx`**: premium gradient generate button, glass provider badges

    **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\ImageGeneratorPanel.tsx`

    ### A. Generate button — active state
    Current:
    ```
    'bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white shadow-lg shadow-purple-500/20'
    ```
    New:
    ```
    'btn-primary shadow-lg'
    ```

    ### B. Prompt textarea
    Current: `className="w-full px-3 py-2.5 bg-slate-800/60 border border-slate-700/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-purple-500 placeholder-slate-500 resize-none"`  
    New: `className="w-full px-3 py-2.5 input-neon rounded-xl text-sm resize-none"`

    ### C. Active style preset
    Current: `'bg-purple-600/30 text-purple-300 border border-purple-500/40'`  
    New: `'bg-cyan-500/15 text-cyan-300 border border-cyan-500/35'`

    ### D. Active aspect ratio tile
    Current: `'bg-indigo-600/20 text-indigo-300 border-indigo-500/40'`  
    New: `'bg-cyan-500/15 text-cyan-300 border-cyan-500/35'`

    ### E. Provider dot — active/available
    Current: `className={`w-1.5 h-1.5 rounded-full ${providers[p.key] ? 'bg-green-400' : 'bg-slate-600'}`}`  
    New for active: `'bg-cyan-400 shadow-[0_0_6px_rgba(6,182,212,0.8)]'`

    **Verify:** Generate button has cyan-to-violet gradient glow.

---

- [ ] 14. **Modify `MediaControls.tsx`** and **`SpotifyPlayer.tsx`**: dark glass player, neon controls, cyan accents

    **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\MediaControls.tsx`, `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\SpotifyPlayer.tsx`

    **MediaControls.tsx changes:**

    ### A. Tab switcher header container
    Current: `className="glass-morphism p-3 rounded-xl flex-shrink-0"`  
    No change (glass-morphism override handles it).

    ### B. Active Spotify tab button
    Current: `'bg-green-500/20 text-green-300 border border-green-500/30'` — keep (Spotify's brand color).

    ### C. Active YouTube/Local tab buttons
    Current: `'bg-purple-600/20 text-purple-300 border border-purple-500/30'`  
    New: `'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'`

    ### D. YouTube search input
    Current: `bg-slate-800/50 border border-slate-600/50 ... focus:ring-purple-500` pattern →  
    New: `input-neon`

    ### E. Search button
    Current: `className="px-4 py-2.5 bg-gradient-to-r from-blue-600 to-purple-600 rounded-xl hover:from-blue-700 hover:to-purple-700 ... font-semibold ..."`  
    New: `className="px-4 py-2.5 btn-primary rounded-xl font-semibold ..."`

    ### F. YouTube video item
    Current: `'bg-red-900/20 ring-1 ring-red-500/40'` playing state — keep (red for YouTube).
    Current default: `'bg-slate-800/50 hover:bg-slate-700/50'`  
    New default: `'bg-white/5 hover:bg-white/8 hover:border hover:border-cyan-500/15 transition-all'`

    ### G. Local file item
    Same transition: `'bg-slate-800/50 hover:bg-slate-700/50 rounded-xl cursor-pointer transition-all'` →  
    New: `'bg-white/5 hover:bg-white/8 border border-transparent hover:border-cyan-500/15 rounded-xl cursor-pointer transition-all duration-300'`

    **SpotifyPlayer.tsx changes:**  
    The SpotifyPlayer is already themed with green (Spotify brand). Only change surface backgrounds:
    - Every `bg-slate-800/50` or `bg-slate-700/50` card → `bg-white/5`
    - Any `border-slate-700` border → `border-cyan-500/10`
    - Focus rings: `focus:ring-purple-500` → `focus:ring-cyan-500`
    - Search input: apply `input-neon`
    - Keep all Spotify green `text-green-400`, `bg-green-...` classes intact (brand colors).

    **Verify:** Media tab renders with glass dark player; Spotify tab shows green accents; YouTube/Local show cyan accents.

---

- [ ] 15. **Modify `AppLauncher.tsx`**: glass launcher grid, neon icon glows, cyan active states

    **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\AppLauncher.tsx`

    ### A. App grid item — default state
    Current: `'bg-slate-800/50 hover:bg-slate-700/50 border border-transparent'`  
    New: `'bg-white/5 hover:bg-white/8 border border-transparent hover:border-cyan-500/20 hover:shadow-[0_0_12px_rgba(6,182,212,0.12)] transition-all duration-300'`

    ### B. App grid item — launched/success state
    Current: `'bg-green-900/20 border border-green-600/30'`  
    New: `'bg-cyan-900/20 border border-cyan-600/30'`

    ### C. Active category chip
    Current: `'bg-purple-600/20 text-purple-400 border border-purple-500/30'`  
    New: `'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'`

    ### D. Main search input
    Current: `bg-slate-800/50 border border-slate-600/50 ... focus:ring-purple-500` →  
    New: `input-neon`

    ### E. Search/Run button
    Current: `className="px-4 py-2 bg-gradient-to-r from-purple-600 to-indigo-600 rounded-xl hover:from-purple-500 hover:to-indigo-500 ... "`  
    New: `className="px-4 py-2 btn-primary rounded-xl ..."`

    ### F. Recently launched apps
    Current: `className="relative flex flex-col items-center gap-1.5 p-3 bg-slate-800/50 rounded-lg hover:bg-slate-700/50 transition-colors"`  
    New: `className="relative flex flex-col items-center gap-1.5 p-3 bg-white/5 border border-transparent hover:border-cyan-500/20 rounded-lg hover:bg-white/8 transition-all duration-300"`

    ### G. Smart search result card — installed
    Current: `'bg-green-900/10 border-green-600/20'`  
    Keep (green = installed/good).

    ### H. Smart search result card — not installed
    Current: `'bg-slate-800/40 border-slate-600/20'`  
    New: `'bg-white/4 border-cyan-500/10'`

    **Verify:** App grid items glow on hover; active category shows cyan chip.

---

- [ ] 16. **Modify `AstrologyMode.tsx`**: deep space aesthetic — purple/violet dominant, glassmorphism panels

    **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\AstrologyMode.tsx`

    ### A. Header strip
    Current: `className="flex-shrink-0 flex items-center gap-3 px-4 py-3 border-b border-slate-800/60 bg-slate-900/40"`  
    New: `className="flex-shrink-0 flex items-center gap-3 px-4 py-3 border-b border-violet-500/20 bg-violet-950/20 backdrop-blur-sm"`

    ### B. Header gradient icon
    Current: `className="w-8 h-8 rounded-xl bg-gradient-to-br from-indigo-500 via-purple-500 to-pink-500 flex items-center justify-center flex-shrink-0"`  
    New: `className="w-8 h-8 rounded-xl bg-gradient-to-br from-violet-600 via-purple-500 to-indigo-700 flex items-center justify-center flex-shrink-0 shadow-[0_0_12px_rgba(139,92,246,0.5)]"`

    ### C. Birth form container
    Current: `className="flex-shrink-0 px-4 py-3 border-b border-slate-800/60 overflow-y-auto"`  
    New: `className="flex-shrink-0 px-4 py-3 border-b border-violet-500/15 overflow-y-auto bg-violet-950/10"`

    ### D. Birth form inputs
    All `bg-slate-800/60 border border-slate-700/50 ... focus:ring-purple-500` →  
    New: `className="... bg-violet-950/40 border border-violet-500/25 ... focus:outline-none focus:ring-2 focus:ring-violet-500"`

    ### E. Generate Chart button
    Current: `className="w-full py-2.5 bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-500 hover:to-purple-500 rounded-xl text-white font-semibold text-sm transition-all disabled:opacity-60 flex items-center justify-center gap-2"`  
    New: `className="w-full py-2.5 bg-gradient-to-r from-violet-600 to-purple-700 hover:from-violet-500 hover:to-purple-600 rounded-xl text-white font-semibold text-sm transition-all disabled:opacity-60 flex items-center justify-center gap-2 shadow-[0_0_20px_rgba(139,92,246,0.3)]"`

    ### F. Planet grid cell
    Current: `className="flex items-center gap-1.5 bg-slate-800/70 rounded-lg px-2 py-1.5 text-[11px] min-w-0"`  
    New: `className="flex items-center gap-1.5 bg-violet-950/50 border border-violet-500/20 rounded-lg px-2 py-1.5 text-[11px] min-w-0"`

    ### G. User message bubble (astrology)
    Current: `'bg-gradient-to-br from-indigo-600/80 to-purple-600/80 text-white'`  
    New: `'bg-gradient-to-br from-violet-600/80 to-purple-700/80 text-white border border-violet-500/25'`

    ### H. AI message bubble
    Current: `'bg-slate-800/80 text-slate-200 border border-purple-500/20'`  
    New: `'bg-violet-950/60 text-slate-200 border border-violet-500/25 backdrop-blur-sm'`

    ### I. Quick prompts
    Current: `"px-2.5 py-1 text-[11px] bg-slate-800/60 hover:bg-slate-700/60 border border-slate-700/40 hover:border-purple-500/40 rounded-xl text-slate-400 hover:text-slate-200 transition-all disabled:opacity-40 whitespace-nowrap"`  
    New: `"px-2.5 py-1 text-[11px] bg-violet-950/40 hover:bg-violet-900/40 border border-violet-500/20 hover:border-violet-500/50 rounded-xl text-slate-400 hover:text-violet-200 transition-all disabled:opacity-40 whitespace-nowrap"`

    ### J. Input bar container
    Current: `className="flex-shrink-0 px-4 py-3 border-t border-slate-800/60 bg-slate-900/50"`  
    New: `className="flex-shrink-0 px-4 py-3 border-t border-violet-500/15 bg-violet-950/20 backdrop-blur-sm"`

    **Verify:** Astrology mode shows deep violet/purple aesthetic distinct from rest of app.

---

- [ ] 17. **Modify `CommandHistory.tsx`**: terminal-style dark glass, cyan accent stats, neon activity items

    **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\CommandHistory.tsx`

    ### A. Header stats grid
    Current total cell: `className="bg-slate-800/50 p-2.5 rounded-lg text-center"`  
    New: `className="bg-white/5 border border-cyan-500/10 p-2.5 rounded-lg text-center"`

    Current success cell: `className="bg-green-600/20 p-2.5 rounded-lg text-center"` — keep.

    ### B. Search input
    Current: `bg-slate-800/50 border border-slate-600/50 ... focus:ring-purple-500` →  
    New: `input-neon`

    ### C. Active type filter chip
    Current: `'bg-purple-600/20 text-purple-400 border border-purple-500/30'`  
    New: `'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'`

    ### D. Activity list item
    Current selected: `'bg-purple-900/30 ring-1 ring-purple-500/50'`  
    New: `'bg-cyan-500/8 ring-1 ring-cyan-500/40'`

    Current default: `'bg-slate-800/50 hover:bg-slate-700/50'`  
    New: `'bg-white/5 hover:bg-white/8 hover:border hover:border-cyan-500/15 border border-transparent transition-all duration-200'`

    ### E. Command/response detail boxes
    Current: `className="p-3 bg-slate-800/60 rounded-lg"`  
    New: `className="p-3 bg-white/5 border border-cyan-500/10 rounded-lg font-mono text-sm"`

    **Verify:** Activity log has terminal-glass aesthetic; selected item glows cyan.

---

- [ ] 18. **Modify `FileScanner.tsx`**: glass drag-drop zone, cyan upload progress

    **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\FileScanner.tsx`

    ### A. Dropzone root
    The existing dropzone root props from `useDropzone` attach to a wrapper div. The existing border pattern uses `border-slate-600` or similar. Change to:  
    `border-2 border-dashed border-cyan-500/25 hover:border-cyan-500/50 bg-white/3 rounded-xl transition-all duration-300`

    ### B. Active drag state  
    When `isDragActive`: add `bg-cyan-500/8 border-cyan-500/50` classes.

    ### C. Scanned file items
    Current: `bg-slate-800/50` backgrounds →  
    New: `bg-white/5 border border-cyan-500/10`

    **Verify:** Drag-drop zone shows cyan dashed border.

---

- [ ] 19. **Modify `FileUploadPanel.tsx`**: glass upload panel, neon file type cards

    **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\FileUploadPanel.tsx`

    ### A. Main panel container
    Current: `className="absolute top-0 right-0 bottom-0 z-30 w-full sm:w-[420px] bg-slate-950/95 backdrop-blur-xl border-l border-slate-700/50 shadow-2xl flex flex-col"` (this is in `ChatInterface.tsx`)  
    Change in `ChatInterface.tsx` (item 7 scope) this panel wrapper:  
    New: `className="absolute top-0 right-0 bottom-0 z-30 w-full sm:w-[420px] bg-midnight-900/95 backdrop-blur-xl border-l border-cyan-500/15 shadow-2xl flex flex-col"`

    ### B. Inside FileUploadPanel — file type picker chips and upload dropzone  
    Follow the same `bg-white/5 border-cyan-500/10` pattern for all card surfaces.  
    Progress bars: change `bg-purple-500` → `bg-gradient-to-r from-cyan-500 to-violet-600`.

    **Verify:** File upload panel slides in with midnight background and cyan border.

---

- [ ] 20. **Modify `FolderPermissions.tsx`**: glass panels, cyan accent for authorized folder list

    **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\FolderPermissions.tsx`

    ### A. Add Folder input
    Current: `bg-slate-800/50 border border-slate-600/50 ... focus:ring-purple-500` →  
    New: `input-neon`

    ### B. Add button
    Current: gradient blue-to-purple →  
    New: `btn-primary`

    ### C. Folder item rows
    Current: `bg-slate-800/50` background →  
    New: `bg-white/5 border border-cyan-500/10 hover:border-cyan-500/25 transition-all`

    **Verify:** Folder permissions panel renders with cyan border folder items.

---

- [ ] 21. **Modify `EmergencyFinder.tsx`**: preserve emergency red accents, add glass surfaces

    **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\EmergencyFinder.tsx`

    This component is loaded dynamically (SSR disabled). The emergency red must be preserved for safety legibility.

    ### A. Surface backgrounds only
    Change only `bg-slate-900`, `bg-slate-800` card backgrounds → `bg-midnight-900/90` or `bg-white/5` where these are card/panel wrapper divs (not text, not emergency alert elements).

    ### B. Add `backdrop-blur-md` to the main wrapper div if it has a background.

    ### C. Preserve absolutely: all `text-red-*`, `bg-red-*`, `border-red-*` classes (emergency indicators), all map/Leaflet container divs (do not touch map rendering), all alert/emergency location cards.

    ### D. Search input
    Current `bg-slate-800` input → `input-neon`.

    **Verify:** Emergency finder loads (SSR disabled), map renders, red accents preserved.

---

- [ ] 22. **Modify `ChatHistory.tsx`**: glass sidebar with midnight background

    **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\ChatHistory.tsx`

    ### A. Main container
    Change `bg-slate-900` / `bg-slate-800/50` backgrounds → `bg-midnight-900/60` / `bg-white/5`.

    ### B. Active conversation item
    Current: `bg-purple-900/30` or `bg-slate-700/50` → `bg-cyan-500/10 border border-cyan-500/20`.

    ### C. Hover items
    `hover:bg-slate-800` → `hover:bg-white/5`.

    ### D. New conversation button
    Current gradient → `btn-primary`.

    **Verify:** Chat history sidebar shows glass treatment alongside the main chat panel.

---

- [ ] 23. **Modify `UserMenu.tsx`**: glassmorphism dropdown, cyan accent, neon sign-in buttons

    **Files:** `d:\ARVOS_AI_Assistant_MARK_I\frontend\src\components\UserMenu.tsx`

    ### A. Guest sign-up button
    Current: `className="px-3 py-1.5 bg-indigo-600/20 hover:bg-indigo-600/30 border border-indigo-500/30 rounded-lg text-xs text-indigo-300 transition-all"`  
    New: `className="px-3 py-1.5 bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-500/30 rounded-lg text-xs text-cyan-300 transition-all"`

    ### B. Guest sign-in button
    Current: `className="px-3 py-1.5 bg-slate-700/50 hover:bg-slate-600/50 rounded-lg text-xs text-slate-300 transition-all"`  
    New: `className="px-3 py-1.5 bg-white/8 hover:bg-white/12 rounded-lg text-xs text-slate-300 transition-all"`

    ### C. Dropdown menu outer
    Already uses `glass-morphism`. No additional change needed beyond the global override.

    ### D. Dropdown border
    Current: `border-b border-slate-700/50` → `border-b border-cyan-500/10`

    **Verify:** Header sign-in buttons show cyan treatment; dropdown glass appears.

---

## Digest

### Files touched and what changes

| File | Block changed | Test / verification |
|---|---|---|
| `src/app/globals.css` | `:root` additions; `.app-shell-bg`; `.glass-morphism` override; all new keyframes and utility classes appended | `npm run build` |
| `tailwind.config.js` | `colors.neon`, `colors.midnight`, `animation.*`, `keyframes.*` additions under `theme.extend` | `npm run build` |
| `src/components/AuroraBackground.tsx` | New file — static markup only | `npm run build` |
| `src/app/layout.tsx` | Import `AuroraBackground`; insert as first child of `app-shell-bg` div | `npm run dev` — visual check |
| `src/app/page.tsx` | `Home` root div bg removal; `Sidebar` aside/nav/border classNames; `Header` classNames; `DashboardCard` classNames + whileHover; voice orb ring color; orb gradient states; quick command button; toolbar buttons; history bubble colors | `npm run dev` — all 4 tabs |
| `src/components/StatusIndicator.tsx` | `connected` state bgColor, borderColor, text color, inner dot markup | Visual check in sidebar |
| `src/components/ChatInterface.tsx` | Header border; mode selector; message bubble backgrounds; input textarea; input bar border; send button; panel toggle buttons; panel slide-in background | Chat tab |
| `src/components/WeatherWidget.tsx` | Search input; search button; temperature text; stat cells; forecast rows | Dashboard → Weather |
| `src/components/NewsWidget.tsx` | Search input; search/refresh buttons; category chips; article items; preview fallback; read button | Dashboard → News |
| `src/components/SettingsPanel.tsx` | Active tab; section headings; all inputs/selects; toggle buttons; reset modal | Dashboard → Settings |
| `src/components/AuthModal.tsx` | Overlay background; modal card ring; header border; all form inputs; submit buttons; mode switch text | Auth modal |
| `src/components/MemoryPanel.tsx` | Add button; memory item border; search input; category filter; form inputs | Dashboard → AI Memory |
| `src/components/ImageGeneratorPanel.tsx` | Generate button; prompt textarea; active style/ratio; provider dots | Chat → Image Generator |
| `src/components/MediaControls.tsx` | Active YouTube/Local tabs; search input; search button; default video/file item backgrounds | Dashboard → Media |
| `src/components/SpotifyPlayer.tsx` | Surface backgrounds only; border colors; focus rings; search input | Dashboard → Media → Spotify |
| `src/components/AppLauncher.tsx` | App grid items; launched state; category chips; search input; run button; recent apps; smart search results | Dashboard → App Launcher |
| `src/components/AstrologyMode.tsx` | Header strip; header icon; birth form; form inputs; generate button; planet cells; message bubbles; quick prompts; input bar | Chat → Astrology |
| `src/components/CommandHistory.tsx` | Stats grid; search input; type filter chips; list items; detail boxes | Dashboard → Recent Activity |
| `src/components/FileScanner.tsx` | Dropzone border; active drag state; scanned file items | Dashboard → File Scanner |
| `src/components/FileUploadPanel.tsx` | Progress bars; file type cards | Via chat upload panel |
| `src/components/FolderPermissions.tsx` | Add input; Add button; folder item rows | Dashboard → Folder Permissions |
| `src/components/EmergencyFinder.tsx` | Surface backgrounds only; search input; emergency red fully preserved | Emergency tab |
| `src/components/ChatHistory.tsx` | Container backgrounds; active conv item; hover; new conv button | Chat sidebar |
| `src/components/UserMenu.tsx` | Guest buttons; dropdown border | Header |

### Not touched (preservation rules)
- `src/components/ArvosLogo.tsx` — zero changes
- `next.config.js` — zero changes
- `src/lib/api.ts`, `src/lib/settings.ts`, `src/lib/notifications.ts` — zero changes
- `src/contexts/AuthContext.tsx`, `src/contexts/SettingsContext.tsx` — zero changes
- All backend files — zero changes

### Build/test commands
- Build: `cd d:\ARVOS_AI_Assistant_MARK_I\frontend && npm run build`
- Dev: `cd d:\ARVOS_AI_Assistant_MARK_I\frontend && npm run dev`
- No separate unit test framework is configured; all verification is visual + build-pass.

### Implementation order rationale
Steps 1–2 (CSS/Tailwind) must precede all component edits because components reference the new utility classes. Step 3 (AuroraBackground) must precede step 4 (layout.tsx import). Step 4 must precede step 5+ so the background layer is present during component visual checks. Steps 5–23 are independent of each other and can be done in any order after the foundation (steps 1–4) is in place.
