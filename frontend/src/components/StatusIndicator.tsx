'use client'

import { motion } from 'framer-motion'
import { 
  SignalIcon, 
  ExclamationTriangleIcon,
  CheckCircleIcon,
  WifiIcon
} from '@heroicons/react/24/outline'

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
          text: 'Connected'
        }
      case 'connecting':
        return {
          color: 'text-yellow-400',
          bgColor: 'bg-yellow-600/20',
          borderColor: 'border-yellow-500/30',
          icon: WifiIcon,
          text: 'Connecting'
        }
      case 'disconnected':
        return {
          color: 'text-red-400',
          bgColor: 'bg-red-600/20',
          borderColor: 'border-red-500/30',
          icon: ExclamationTriangleIcon,
          text: 'Disconnected'
        }
      default:
        return {
          color: 'text-slate-400',
          bgColor: 'bg-slate-600/20',
          borderColor: 'border-slate-500/30',
          icon: SignalIcon,
          text: 'Unknown'
        }
    }
  }

  const config = getStatusConfig()
  const Icon = config.icon

  return (
    <div className={`flex items-center gap-2 px-3 py-2 rounded-lg border ${config.bgColor} ${config.borderColor}`}>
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
          <motion.div
            className="absolute inset-0 rounded-full bg-green-400"
            animate={{ scale: [1, 0, 1] }}
            transition={{ duration: 2, repeat: Infinity }}
          />
        )}
      </div>
      <span className={`text-xs font-medium ${config.color}`}>{config.text}</span>
    </div>
  )
}
