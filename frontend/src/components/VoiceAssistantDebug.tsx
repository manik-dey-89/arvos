'use client'

import { useState, useRef, useEffect } from 'react'
import { API_URL } from '@/lib/api'
import { MicrophoneIcon, StopIcon } from '@heroicons/react/24/outline'
import toast from 'react-hot-toast'

interface VoiceAssistantDebugProps {
  isListening: boolean
  setIsListening: (listening: boolean) => void
  isProcessing: boolean
  setIsProcessing: (processing: boolean) => void
}

export function VoiceAssistantDebug({ 
  isListening, 
  setIsListening, 
  isProcessing, 
  setIsProcessing
}: VoiceAssistantDebugProps) {
  const [transcript, setTranscript] = useState('')
  const [response, setResponse] = useState('')
  const [debugLog, setDebugLog] = useState<string[]>([])
  const [error, setError] = useState('')
  const [step, setStep] = useState('initializing')

  const recognitionRef = useRef<any>(null)

  // Add to debug log
  const addLog = (message: string) => {
    const timestamp = new Date().toLocaleTimeString()
    setDebugLog(prev => [...prev, `[${timestamp}] ${message}`])
    console.log(`[VoiceAssistant] ${message}`)
  }

  // Initialize and test everything
  useEffect(() => {
    addLog('Component mounted')
    setStep('checking-support')

    const checkSupport = () => {
      addLog('Checking browser support...')
      
      // Check Speech Recognition
      const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
      if (!SpeechRecognition) {
        const errorMsg = 'Speech Recognition not supported'
        addLog(`ERROR: ${errorMsg}`)
        setError(errorMsg)
        setStep('error')
        return false
      }
      addLog('✅ Speech Recognition supported')

      // Check Speech Synthesis
      if (!('speechSynthesis' in window)) {
        const errorMsg = 'Speech Synthesis not supported'
        addLog(`ERROR: ${errorMsg}`)
        setError(errorMsg)
        setStep('error')
        return false
      }
      addLog('✅ Speech Synthesis supported')

      // Check Microphone
      navigator.mediaDevices.getUserMedia({ audio: true })
        .then(() => {
          addLog('✅ Microphone access granted')
          setStep('ready')
        })
        .catch((err) => {
          const errorMsg = `Microphone access denied: ${err.name}`
          addLog(`ERROR: ${errorMsg}`)
          setError(errorMsg)
          setStep('error')
        })

      return true
    }

    const timer = setTimeout(checkSupport, 100)
    return () => clearTimeout(timer)
  }, [])

  // Simple text-to-speech with error handling
  const speak = (text: string) => {
    addLog('Starting text-to-speech...')
    
    try {
      if (!window.speechSynthesis) {
        throw new Error('Speech synthesis not available')
      }

      window.speechSynthesis.cancel()
      
      const utterance = new SpeechSynthesisUtterance(text)
      utterance.rate = 1
      utterance.volume = 0.8
      
      utterance.onstart = () => addLog('Speech started')
      utterance.onend = () => addLog('Speech ended')
      utterance.onerror = (event) => addLog(`Speech error: ${event.error}`)
      
      window.speechSynthesis.speak(utterance)
      addLog('Speech synthesis initiated')
      
    } catch (error) {
      addLog(`Speech synthesis error: ${error}`)
    }
  }

  // Simple API call with detailed logging
  const callAPI = async (message: string) => {
    addLog('Starting API call...')
    setStep('calling-api')
    
    try {
      setIsProcessing(true)
      
      addLog(`Sending: "${message}"`)
      
      const controller = new AbortController()
      const timeoutId = setTimeout(() => controller.abort(), 10000)
      
      const response = await fetch(`${API_URL}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message }),
        signal: controller.signal
      })

      clearTimeout(timeoutId)
      addLog(`Response status: ${response.status}`)

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`)
      }

      const data = await response.json()
      addLog(`Response data: ${JSON.stringify(data).substring(0, 100)}...`)
      
      const aiResponse = data.reply || data.response

      if (aiResponse) {
        addLog(`AI response received: ${aiResponse.substring(0, 50)}...`)
        setResponse(aiResponse)
        setStep('speaking')
        speak(aiResponse)
      } else {
        addLog('ERROR: No response in data')
        setResponse('No response received')
      }
      
    } catch (error: any) {
      addLog(`API Error: ${error.name} - ${error.message}`)
      setResponse(`API Error: ${error.message}`)
      
      if (error.name === 'AbortError') {
        toast.error('Request timed out')
      } else {
        toast.error('Failed to connect to AI')
      }
    } finally {
      setIsProcessing(false)
      setStep('ready')
    }
  }

  // Start listening with comprehensive error handling
  const startListening = () => {
    addLog('Start listening requested')
    
    if (step === 'error') {
      addLog('Cannot start - in error state')
      return
    }

    if (isListening || isProcessing) {
      addLog('Cannot start - already listening or processing')
      return
    }

    try {
      setStep('starting-recognition')
      addLog('Creating SpeechRecognition instance...')
      
      const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
      const recognition = new SpeechRecognition()
      
      recognition.continuous = false
      recognition.interimResults = true
      recognition.lang = 'en-US'
      recognition.maxAlternatives = 1

      recognition.onstart = () => {
        addLog('✅ Speech recognition started')
        setIsListening(true)
        setError('')
        setStep('listening')
      }

      recognition.onresult = (event: any) => {
        addLog(`Speech result received: ${event.results.length} results`)
        
        const result = event.results[0]
        if (result.isFinal) {
          const transcript = result[0].transcript
          addLog(`✅ Final transcript: "${transcript}"`)
          setTranscript(transcript)
          setIsListening(false)
          setStep('ready')
          callAPI(transcript)
        } else {
          const interim = result[0].transcript
          addLog(`Interim: "${interim}"`)
          setTranscript(interim)
        }
      }

      recognition.onerror = (event: any) => {
        addLog(`❌ Speech recognition error: ${event.error}`)
        setIsListening(false)
        setError(`Speech error: ${event.error}`)
        setStep('error')
        
        if (event.error === 'no-speech') {
          toast('No speech detected')
        } else if (event.error === 'not-allowed') {
          toast.error('Microphone permission denied')
        } else if (event.error === 'network') {
          toast.error('Network error')
        } else {
          toast.error(`Speech error: ${event.error}`)
        }
      }

      recognition.onend = () => {
        addLog('Speech recognition ended')
        setIsListening(false)
        if (step !== 'calling-api' && step !== 'speaking') {
          setStep('ready')
        }
      }

      recognitionRef.current = recognition
      
      addLog('Starting recognition...')
      recognition.start()
      
    } catch (error) {
      addLog(`❌ Start listening error: ${error}`)
      setError(`Failed to start: ${error}`)
      setIsListening(false)
      setStep('error')
    }
  }

  // Stop listening
  const stopListening = () => {
    addLog('Stop listening requested')
    
    if (recognitionRef.current) {
      addLog('Stopping recognition...')
      recognitionRef.current.stop()
      recognitionRef.current = null
    }
    
    setIsListening(false)
    setStep('ready')
  }

  // Clear logs
  const clearLogs = () => {
    setDebugLog([])
    addLog('Logs cleared')
  }

  // Reset error
  const resetError = () => {
    setError('')
    setStep('ready')
    addLog('Error reset')
  }

  // Error state
  if (error) {
    return (
      <div className="h-full flex flex-col space-y-4 p-4">
        <div className="text-red-500 text-4xl text-center">⚠️</div>
        <h3 className="text-red-400 font-semibold text-center">Voice Error</h3>
        <p className="text-gray-300 text-center">{error}</p>
        <div className="flex justify-center space-x-4">
          <button
            onClick={resetError}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg"
          >
            Reset
          </button>
          <button
            onClick={clearLogs}
            className="px-4 py-2 bg-gray-600 hover:bg-gray-700 text-white rounded-lg"
          >
            Clear Logs
          </button>
        </div>
        
        {/* Debug Log */}
        <div className="bg-black/50 p-4 rounded-lg max-h-64 overflow-y-auto">
          <h4 className="text-white font-semibold mb-2">Debug Log:</h4>
          {debugLog.map((log, index) => (
            <div key={index} className="text-green-400 text-xs font-mono">
              {log}
            </div>
          ))}
        </div>
      </div>
    )
  }

  return (
    <div className="h-full flex flex-col space-y-4 p-4">
      {/* Status */}
      <div className="text-center">
        <div className="text-sm text-gray-400">Status: {step}</div>
        {isListening && (
          <div className="text-orange-400 animate-pulse">🎤 Listening...</div>
        )}
        {isProcessing && (
          <div className="text-blue-400 animate-pulse">⚡ Processing...</div>
        )}
      </div>

      {/* Main Control */}
      <div className="flex justify-center">
        <button
          onClick={isListening ? stopListening : startListening}
          disabled={isProcessing || step !== 'ready'}
          className={`w-20 h-20 rounded-full flex items-center justify-center transition-all ${
            isListening 
              ? 'bg-red-600 hover:bg-red-700 animate-pulse' 
              : isProcessing || step !== 'ready'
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

      {/* Debug Log */}
      <div className="bg-black/50 p-3 rounded-lg flex-1">
        <div className="flex justify-between items-center mb-2">
          <h4 className="text-white font-semibold text-sm">Debug Log:</h4>
          <button
            onClick={clearLogs}
            className="px-2 py-1 bg-gray-600 hover:bg-gray-700 text-white rounded text-xs"
          >
            Clear
          </button>
        </div>
        <div className="max-h-48 overflow-y-auto">
          {debugLog.map((log, index) => (
            <div key={index} className="text-green-400 text-xs font-mono">
              {log}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
