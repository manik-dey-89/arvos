'use client'

import { useState, useRef, useEffect } from 'react'
import { API_URL } from '@/lib/api'
import { MicrophoneIcon, StopIcon } from '@heroicons/react/24/outline'
import toast from 'react-hot-toast'

interface VoiceAssistantSimpleProps {
  isListening: boolean
  setIsListening: (listening: boolean) => void
  isProcessing: boolean
  setIsProcessing: (processing: boolean) => void
}

export function VoiceAssistantSimple({ 
  isListening, 
  setIsListening, 
  isProcessing, 
  setIsProcessing
}: VoiceAssistantSimpleProps) {
  const [transcript, setTranscript] = useState('')
  const [response, setResponse] = useState('')
  const [isSupported, setIsSupported] = useState(false)
  const [error, setError] = useState('')

  const recognitionRef = useRef<any>(null)

  // Check browser support on mount
  useEffect(() => {
    const checkSupport = () => {
      const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
      const hasSpeechSynthesis = 'speechSynthesis' in window
      
      if (!SpeechRecognition) {
        setError('Speech recognition not supported in this browser')
        setIsSupported(false)
        return false
      }
      
      if (!hasSpeechSynthesis) {
        setError('Text-to-speech not supported in this browser')
        setIsSupported(false)
        return false
      }
      
      setIsSupported(true)
      return true
    }

    checkSupport()
  }, [])

  // Simple text-to-speech
  const speak = (text: string) => {
    if (!window.speechSynthesis) return

    window.speechSynthesis.cancel()
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.rate = 1
    utterance.volume = 0.8
    window.speechSynthesis.speak(utterance)
  }

  // Simple API call
  const callAPI = async (message: string) => {
    try {
      setIsProcessing(true)
      
      const response = await fetch(`${API_URL}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message }),
      })

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`)
      }

      const data = await response.json()
      const aiResponse = data.reply || data.response

      if (aiResponse) {
        setResponse(aiResponse)
        speak(aiResponse)
      } else {
        setResponse('No response received')
      }
    } catch (error) {
      console.error('API Error:', error)
      setResponse('Failed to connect to AI')
      toast.error('Failed to connect to AI backend')
    } finally {
      setIsProcessing(false)
    }
  }

  // Start listening
  const startListening = () => {
    if (!isSupported) {
      toast.error('Voice features not supported')
      return
    }

    if (isListening || isProcessing) {
      return
    }

    try {
      const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
      const recognition = new SpeechRecognition()
      
      recognition.continuous = false
      recognition.interimResults = true
      recognition.lang = 'en-US'

      recognition.onstart = () => {
        setIsListening(true)
        setError('')
      }

      recognition.onresult = (event: any) => {
        const result = event.results[0]
        if (result.isFinal) {
          const transcript = result[0].transcript
          setTranscript(transcript)
          setIsListening(false)
          callAPI(transcript)
        }
      }

      recognition.onerror = (event: any) => {
        console.error('Speech error:', event.error)
        setIsListening(false)
        setError(`Speech error: ${event.error}`)
        
        if (event.error === 'no-speech') {
          toast('No speech detected')
        } else if (event.error === 'not-allowed') {
          toast.error('Microphone permission denied')
        } else {
          toast.error('Speech recognition error')
        }
      }

      recognition.onend = () => {
        setIsListening(false)
      }

      recognitionRef.current = recognition
      recognition.start()
      
    } catch (error) {
      console.error('Start error:', error)
      setError('Failed to start speech recognition')
      setIsListening(false)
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

  // Reset error
  const resetError = () => {
    setError('')
  }

  // Error state
  if (error) {
    return (
      <div className="h-full flex flex-col items-center justify-center space-y-4">
        <div className="text-red-500 text-4xl">⚠️</div>
        <h3 className="text-red-400 font-semibold">Voice Error</h3>
        <p className="text-gray-300 text-center max-w-md">{error}</p>
        <button
          onClick={resetError}
          className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg"
        >
          Try Again
        </button>
      </div>
    )
  }

  // Not supported state
  if (!isSupported) {
    return (
      <div className="h-full flex flex-col items-center justify-center space-y-4">
        <div className="text-yellow-500 text-4xl">🔇</div>
        <h3 className="text-yellow-400 font-semibold">Voice Not Supported</h3>
        <p className="text-gray-300 text-center max-w-md">
          Voice features are not supported in your browser. Please use Chrome, Edge, or Safari.
        </p>
      </div>
    )
  }

  return (
    <div className="h-full flex flex-col space-y-6">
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
          disabled={isProcessing}
          className={`w-24 h-24 rounded-full flex items-center justify-center transition-all ${
            isListening 
              ? 'bg-red-600 hover:bg-red-700 animate-pulse' 
              : isProcessing
                ? 'bg-gray-600 cursor-not-allowed'
                : 'bg-orange-600 hover:bg-orange-700'
          }`}
        >
          {isListening ? (
            <StopIcon className="w-8 h-8 text-white" />
          ) : (
            <MicrophoneIcon className="w-8 h-8 text-white" />
          )}
        </button>
      </div>

      {/* Transcript */}
      <div className="bg-white/10 backdrop-blur p-4 rounded-lg">
        <h3 className="text-white font-semibold mb-2">You Said:</h3>
        <p className="text-gray-300 min-h-[60px]">
          {transcript || 'Your speech will appear here...'}
        </p>
      </div>

      {/* Response */}
      <div className="bg-white/10 backdrop-blur p-4 rounded-lg">
        <h3 className="text-white font-semibold mb-2">AI Response:</h3>
        <p className="text-gray-300 min-h-[60px]">
          {response || 'AI response will appear here...'}
        </p>
      </div>

      {/* Instructions */}
      <div className="text-center text-gray-400 text-sm">
        <p>Click the microphone to start speaking</p>
        <p>Works best with Chrome, Edge, or Safari</p>
      </div>
    </div>
  )
}
