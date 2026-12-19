'use client'

import { motion } from 'framer-motion'
import { 
  SignalIcon, 
  ExclamationTriangleIcon,
  CheckCircleIcon,
  WifiIcon
} from '@heroicons/react/24/outline'
import { EnergyRing } from './EnergyRing'

interface StatusIndicatorProps {
  status: 'connected' | 'disconnected' | 'connecting'
}

export function StatusIndicator({ status }: StatusIndicatorProps) {
  const getStatusConfig = () => {
    switch (status) {
      case 'connected':
        return {
          color: 'text-green-400',
          bgColor: 'bg-green-600/20',
          borderColor: 'border-green-500/30',
          icon: CheckCircleIcon,
          text: 'Connected',
          ringColor: 'cyan' as const,
          ringValue: 100,
        }
      case 'connecting':
        return {
          color: 'text-yellow-400',
          bgColor: 'bg-yellow-600/20',
          borderColor: 'border-yellow-500/30',
          icon: WifiIcon,
          text: 'Connecting',
          ringColor: 'violet' as const,
          ringValue: 50,
        }
      case 'disconnected':
        return {
          color: 'text-red-400',
          bgColor: 'bg-red-600/20',
          borderColor: 'border-red-500/30',
          icon: ExclamationTriangleIcon,
          text: 'Disconnected',
          ringColor: 'purple' as const,
          ringValue: 10,
        }
      default:
        return {
          color: 'text-slate-400',
          bgColor: 'bg-slate-600/20',
          borderColor: 'border-slate-500/30',
          icon: SignalIcon,
          text: 'Unknown',
          ringColor: 'purple' as const,
          ringValue: 0,
        }
    }
  }

  const config = getStatusConfig()
  const Icon = config.icon

  return (
    <div className={`glass-card flex items-center gap-2 px-3 py-2 rounded-lg border ${config.bgColor} ${config.borderColor}`}>
      <div className="relative">
        <Icon className={`w-4 h-4 ${config.color}`} />
        {status === 'connecting' && (
          <motion.div
            className="absolute inset-0 rounded-full border-2 border-yellow-400"
            animate={{ scale: [1, 1.5, 1] }}
            transition={{ duration: 1, repeat: Infinity }}
          />
        )}
        {status === 'connected' && (
          <div className="cyan-status-dot absolute inset-0" />
        )}
      </div>
      <span className={`text-xs font-medium ${config.color}`}>{config.text}</span>
      <EnergyRing size={36} color={config.ringColor} value={config.ringValue} speed="slow" />
    </div>
  )
}

