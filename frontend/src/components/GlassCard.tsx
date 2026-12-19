import { ReactNode } from 'react'
interface GlassCardProps { children: ReactNode; className?: string; variant?: 'default' | 'purple' }
export function GlassCard({ children, className = '', variant = 'default' }: GlassCardProps) {
  const base = variant === 'purple' ? 'glass-card-purple' : 'glass-card'
  return <div className={`${base} ${className}`}>{children}</div>
}
