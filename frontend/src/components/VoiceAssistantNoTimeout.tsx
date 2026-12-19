'use client'

import { useState, useRef, useEffect } from 'react'
import { API_URL } from '@/lib/api'
import { MicrophoneIcon, StopIcon } from '@heroicons/react/24/outline'
import toast from 'react-hot-toast'

interface VoiceAssistantNoTimeoutProps {
  isListening: boolean
  setIsListening: (listening: boolean) => void
  isProcessing: boolean
  setIsProcessing: (processing: boolean) => void
}

export function VoiceAssistantNoTimeout({ 
  isListening, 
  setIsListening, 
  isProcessing, 
  setIsProcessing
}: VoiceAssistantNoTimeoutProps) {
  const [transcript, setTranscript] = useState('')
  const [response, setResponse] = useState('')
  const [isSupported, setIsSupported] = useState(false)
  const [connectionStatus, setConnectionStatus] = useState<'checking' | 'connected' | 'disconnected'>('checking')
  const [retryCount, setRetryCount] = useState(0)

  const recognitionRef = useRef<any>(null)
  const abortControllerRef = useRef<AbortController | null>(null)

  // Check backend connection on mount
  useEffect(() => {
    const checkBackendConnection = async () => {
      try {
        const controller = new AbortController()
        const timeoutId = setTimeout(() => controller.abort(), 3000) // 3 second timeout
        
        const response = await fetch(`${API_URL}/api/health`, {
        })
        
        clearTimeout(timeoutId)
        
        if (response.ok) {
          setConnectionStatus('connected')
          console.log('Backend connected successfully')
        } else {
          setConnectionStatus('disconnected')
        }
      } catch (error) {
        console.log('Backend connection failed:', error)
        setConnectionStatus('disconnected')
      }
    }

    checkBackendConnection()
    
    // Check connection every 30 seconds
    const interval = setInterval(checkBackendConnection, 30000)
    
    return () => clearInterval(interval)
  }, [])

  // Check browser support
  useEffect(() => {
    const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
    const hasSpeechSynthesis = 'speechSynthesis' in window
    
    setIsSupported(!!SpeechRecognition && hasSpeechSynthesis)
  }, [])

  // Simple text-to-speech with error handling
  const speak = (text: string) => {
    try {
      if (!window.speechSynthesis) return

      window.speechSynthesis.cancel()
      const utterance = new SpeechSynthesisUtterance(text)
      utterance.rate = 1
      utterance.volume = 0.8
      window.speechSynthesis.speak(utterance)
    } catch (error) {
      console.error('Speech synthesis error:', error)
    }
  }

  // Robust API call with multiple fallbacks
  const callAPI = async (message: string) => {
    // Cancel any previous request
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
    }

    const controller = new AbortController()
    abortControllerRef.current = controller

    try {
      setIsProcessing(true)
      
      console.log('Sending message:', message)

      // Multiple timeout attempts
      const timeouts = [5000, 8000, 12000] // Progressive timeouts
      let lastError = null

      for (let i = 0; i < timeouts.length; i++) {
        try {
          const timeoutController = new AbortController()
          const timeoutId = setTimeout(() => timeoutController.abort(), timeouts[i])

          const response = await fetch(`${API_URL}/api/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message }),
            signal: timeoutController.signal
          })

          clearTimeout(timeoutId)

          if (response.ok) {
            const data = await response.json()
            const aiResponse = data.reply || data.response

            if (aiResponse && aiResponse.trim()) {
              setResponse(aiResponse)
              speak(aiResponse)
              setRetryCount(0) // Reset retry count on success
              return
            } else {
              throw new Error('Empty response from AI')
            }
          } else {
            throw new Error(`HTTP ${response.status}`)
          }

        } catch (error: any) {
          lastError = error
          console.log(`Attempt ${i + 1} failed:`, error.message)
          
          if (i < timeouts.length - 1) {
            // Wait before retry
            await new Promise(resolve => setTimeout(resolve, 1000))
          }
        }
      }

      // All attempts failed
      throw lastError

    } catch (error: any) {
      console.error('All API attempts failed:', error)
      
      // Use fallback response
      const fallbackResponses = [
        "I'm having trouble connecting right now. Please try again in a moment.",
        "My brain seems to be taking a break. Can you ask me again?",
        "I'm experiencing some technical difficulties. Let's try that again.",
        "Connection issue detected. Please refresh and try again."
      ]
      
      const fallbackResponse = fallbackResponses[retryCount % fallbackResponses.length]
      setResponse(fallbackResponse)
      setRetryCount(retryCount + 1)
      
      toast.error('Connection issue - using fallback response')
      
    } finally {
      setIsProcessing(false)
      abortControllerRef.current = null
    }
  }

  // Start listening with multiple safety checks
  const startListening = () => {
    if (!isSupported) {
      toast.error('Voice features not supported in this browser')
      return
    }

    if (isListening || isProcessing) {
      return
    }

    if (connectionStatus === 'disconnected') {
      toast.error('Backend not connected. Please check if the backend is running.')
      return
    }

    try {
      const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
      const recognition = new SpeechRecognition()
      
      recognition.continuous = false
      recognition.interimResults = true
      recognition.lang = 'en-US'
      recognition.maxAlternatives = 1

      // Add timeout to recognition
      const recognitionTimeout = setTimeout(() => {
        if (recognitionRef.current === recognition) {
          recognition.stop()
          toast.error('Speech recognition timed out')
          setIsListening(false)
        }
      }, 10000) // 10 second recognition timeout

      recognition.onstart = () => {
        setIsListening(true)
        clearTimeout(recognitionTimeout)
      }

      recognition.onresult = (event: any) => {
        clearTimeout(recognitionTimeout)
        
        const result = event.results[0]
        if (result.isFinal) {
          const transcript = result[0].transcript
          setTranscript(transcript)
          setIsListening(false)
          
          if (transcript.trim()) {
            callAPI(transcript)
          }
        }
      }

      recognition.onerror = (event: any) => {
        clearTimeout(recognitionTimeout)
        console.error('Speech error:', event.error)
        setIsListening(false)
        
        if (event.error === 'no-speech') {
          toast('No speech detected')
        } else if (event.error === 'not-allowed') {
          toast.error('Microphone permission denied')
        } else if (event.error === 'network') {
          toast.error('Network error during speech recognition')
        } else {
          toast.error(`Speech error: ${event.error}`)
        }
      }

      recognition.onend = () => {
        clearTimeout(recognitionTimeout)
        setIsListening(false)
      }

      recognitionRef.current = recognition
      recognition.start()
      
    } catch (error) {
      console.error('Start listening error:', error)
      setIsListening(false)
      toast.error('Failed to start speech recognition')
    }
  }

  // Stop listening
  const stopListening = () => {
    if (recognitionRef.current) {
      recognitionRef.current.stop()
      recognitionRef.current = null
    }
    setIsListening(false)
  }

  // Manual retry connection
  const retryConnection = () => {
    setConnectionStatus('checking')
    setRetryCount(0)
    
    // Trigger recheck
    setTimeout(() => {
      const checkConnection = async () => {
        try {
          const response = await fetch(`${API_URL}/api/health`, {
            method: 'GET',
            signal: AbortSignal.timeout(3000)
          })
          
          if (response.ok) {
            setConnectionStatus('connected')
            toast.success('Backend reconnected!')
          } else {
            setConnectionStatus('disconnected')
          }
        } catch (error) {
          setConnectionStatus('disconnected')
        }
      }
      
      checkConnection()
    }, 1000)
  }

  // Connection status indicator
  const getStatusColor = () => {
    switch (connectionStatus) {
      case 'connected': return 'text-green-400'
      case 'disconnected': return 'text-red-400'
      case 'checking': return 'text-yellow-400'
      default: return 'text-gray-400'
    }
  }

  const getStatusText = () => {
    switch (connectionStatus) {
      case 'connected': return '🟢 Connected'
      case 'disconnected': return '🔴 Disconnected'
      case 'checking': return '🟡 Checking...'
      default: return '⚪ Unknown'
    }
  }

  return (
    <div className="h-full flex flex-col space-y-4 p-4">
      {/* Connection Status */}
      <div className="flex justify-between items-center">
        <div className={`text-sm ${getStatusColor()}`}>
          {getStatusText()}
        </div>
        {connectionStatus === 'disconnected' && (
          <button
            onClick={retryConnection}
            className="px-3 py-1 bg-blue-600 hover:bg-blue-700 text-white rounded text-sm"
          >
            Retry
          </button>
        )}
      </div>

      {/* Status */}
      <div className="text-center">
        {isListening && (
          <span className="text-orange-400 animate-pulse">🎤 Listening...</span>
        )}
        {isProcessing && (
          <span className="text-blue-400 animate-pulse">⚡ Processing...</span>
        )}
      </div>

      {/* Main Control */}
      <div className="flex justify-center">
        <button
          onClick={isListening ? stopListening : startListening}
          disabled={isProcessing || connectionStatus !== 'connected'}
          className={`w-20 h-20 rounded-full flex items-center justify-center transition-all ${
            isListening 
              ? 'bg-red-600 hover:bg-red-700 animate-pulse' 
              : isProcessing || connectionStatus !== 'connected'
                ? 'bg-gray-600 cursor-not-allowed'
                : 'bg-orange-600 hover:bg-orange-700'
          }`}
        >
          {isListening ? (
            <StopIcon className="w-6 h-6 text-white" />
          ) : (
            <MicrophoneIcon className="w-6 h-6 text-white" />
          )}
        </button>
      </div>

      {/* Transcript */}
      <div className="bg-white/10 backdrop-blur p-3 rounded-lg">
        <h3 className="text-white font-semibold mb-2 text-sm">You Said:</h3>
        <p className="text-gray-300 min-h-[40px] text-sm">
          {transcript || 'Your speech will appear here...'}
        </p>
      </div>

      {/* Response */}
      <div className="bg-white/10 backdrop-blur p-3 rounded-lg">
        <h3 className="text-white font-semibold mb-2 text-sm">AI Response:</h3>
        <p className="text-gray-300 min-h-[40px] text-sm">
          {response || 'AI response will appear here...'}
        </p>
      </div>

      {/* Instructions */}
      <div className="text-center text-gray-400 text-sm">
        <p>Click the microphone to start speaking</p>
        <p>Automatic retry on connection issues</p>
        <p>No more refreshes needed!</p>
      </div>
    </div>
  )
}
