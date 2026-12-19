/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    './src/pages/**/*.{js,ts,jsx,tsx,mdx}',
    './src/components/**/*.{js,ts,jsx,tsx,mdx}',
    './src/app/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        midnight: {
          navy: '#020817',
          deep: '#0a0f1e',
        },
        aurora: {
          cyan: '#06b6d4',
          violet: '#8b5cf6',
          purple: '#a855f7',
        },
        arvos: {
          cyan:    '#00E5E8',
          teal:    '#00C8D2',
          navy:    '#06111F',
          obsidian:'#03070D',
          ice:     '#EAFBFF',
          blue:    '#16A8FF',
        },
        primary: {
          50: '#eff6ff',
          100: '#dbeafe',
          200: '#bfdbfe',
          300: '#93c5fd',
          400: '#60a5fa',
          500: '#3b82f6',
          600: '#2563eb',
          700: '#1d4ed8',
          800: '#1e40af',
          900: '#1e3a8a',
        },
        secondary: {
          50: '#f8fafc',
          100: '#f1f5f9',
          200: '#e2e8f0',
          300: '#cbd5e1',
          400: '#94a3b8',
          500: '#64748b',
          600: '#475569',
          700: '#334155',
          800: '#1e293b',
          900: '#0f172a',
        },
        accent: {
          50: '#fdf4ff',
          100: '#fae8ff',
          200: '#f5d0fe',
          300: '#f0abfc',
          400: '#e879f9',
          500: '#d946ef',
          600: '#c026d3',
          700: '#a21caf',
          800: '#86198f',
          900: '#701a75',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
      animation: {
        'fade-in': 'fadeIn 0.5s ease-in-out',
        'slide-up': 'slideUp 0.3s ease-out',
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'aurora-1': 'aurora-1 30s ease-in-out infinite',
        'aurora-2': 'aurora-2 35s ease-in-out infinite',
        'aurora-3': 'aurora-3 25s ease-in-out infinite',
        'float': 'float-particle 15s linear infinite',
        'fade-in-up': 'fadeInUp 0.4s ease both',
        'neon-pulse': 'neon-pulse 2s ease-in-out infinite',
        'cyan-dot': 'cyan-pulse-dot 2s ease-in-out infinite',
      },
      keyframes: {
        fadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        slideUp: {
          '0%': { transform: 'translateY(10px)', opacity: '0' },
          '100%': { transform: 'translateY(0)', opacity: '1' },
        },
        'aurora-1': {
          '0%, 100%': { transform: 'translate(0%, 0%) rotate(0deg) scale(1)', opacity: '0.6' },
          '33%': { transform: 'translate(3%, -4%) rotate(120deg) scale(1.1)', opacity: '0.8' },
          '66%': { transform: 'translate(-2%, 3%) rotate(240deg) scale(0.9)', opacity: '0.5' },
        },
        'aurora-2': {
          '0%, 100%': { transform: 'translate(0%, 0%) rotate(0deg) scale(1.1)', opacity: '0.5' },
          '25%': { transform: 'translate(-4%, 3%) rotate(90deg) scale(0.95)', opacity: '0.7' },
          '75%': { transform: 'translate(3%, -2%) rotate(270deg) scale(1.05)', opacity: '0.4' },
        },
        'aurora-3': {
          '0%, 100%': { transform: 'translate(0%, 0%) scale(1)', opacity: '0.4' },
          '50%': { transform: 'translate(2%, -3%) scale(1.15)', opacity: '0.6' },
        },
        'float-particle': {
          '0%': { transform: 'translateY(100vh) translateX(0px)', opacity: '0' },
          '10%': { opacity: '0.3' },
          '90%': { opacity: '0.3' },
          '100%': { transform: 'translateY(-10vh) translateX(30px)', opacity: '0' },
        },
        'fadeInUp': {
          'from': { opacity: '0', transform: 'translateY(20px)' },
          'to': { opacity: '1', transform: 'translateY(0)' },
        },
        'neon-pulse': {
          '0%, 100%': { boxShadow: '0 0 5px rgba(6,182,212,0.4), 0 0 10px rgba(6,182,212,0.2)' },
          '50%': { boxShadow: '0 0 20px rgba(6,182,212,0.8), 0 0 40px rgba(6,182,212,0.4)' },
        },
        'cyan-pulse-dot': {
          '0%, 100%': { boxShadow: '0 0 0 0 rgba(6,182,212,0.7)' },
          '50%': { boxShadow: '0 0 0 6px rgba(6,182,212,0)' },
        },
      },
      boxShadow: {
        'glow-cyan': '0 0 20px rgba(6,182,212,0.4)',
        'glow-violet': '0 0 20px rgba(139,92,246,0.4)',
        'glass': '0 0 30px rgba(6,182,212,0.05), 0 8px 32px rgba(0,0,0,0.4)',
      },
    },
  },
  plugins: [],
}
