'use client'

import { useState, useRef } from 'react'
import { MicrophoneIcon, StopIcon } from '@heroicons/react/24/outline'

interface VoiceAssistantBulletproofProps {
  isListening: boolean
  setIsListening: (listening: boolean) => void
  isProcessing: boolean
  setIsProcessing: (processing: boolean) => void
}

export function VoiceAssistantBulletproof({ 
  isListening, 
  setIsListening, 
  isProcessing, 
  setIsProcessing
}: VoiceAssistantBulletproofProps) {
  const [transcript, setTranscript] = useState('')
  const [response, setResponse] = useState('')

  const recognitionRef = useRef<any>(null)

  // Simple responses - no API calls
  const simpleResponses = {
    'hello': 'Hello! How can I help you?',
    'hi': 'Hi there! What can I do for you?',
    'hey': 'Hey! Ready to assist.',
    'what time': `The time is ${new Date().toLocaleTimeString()}`,
    'what date': `Today is ${new Date().toLocaleDateString()}`,
    'how are you': 'I\'m doing great, thanks for asking!',
    'thank': 'You\'re welcome!',
    'bye': 'Goodbye! Have a great day!',
    'help': 'I can answer questions and chat with you. Just ask anything!',
    'weather': 'I can\'t check weather, but you can use a weather app.',
    'name': 'I\'m your voice assistant.',
    'default': 'That\'s interesting! Tell me more.'
  }

  // Get response instantly
  const getResponse = (text: string) => {
    const lower = text.toLowerCase()
    
    for (const [key, value] of Object.entries(simpleResponses)) {
      if (lower.includes(key)) {
        return value
      }
    }
    return simpleResponses.default
  }

  // Simple text-to-speech
  const speak = (text: string) => {
    if ('speechSynthesis' in window) {
      const utterance = new SpeechSynthesisUtterance(text)
      utterance.rate = 1
      window.speechSynthesis.speak(utterance)
    }
  }

  // Start listening
  const startListening = () => {
    if (isListening || isProcessing) return

    const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
    if (!SpeechRecognition) {
      alert('Speech recognition not supported')
      return
    }

    try {
      const recognition = new SpeechRecognition()
      recognition.continuous = false
      recognition.interimResults = false
      recognition.lang = 'en-US'

      recognition.onstart = () => {
        setIsListening(true)
      }

      recognition.onresult = (event: any) => {
        const text = event.results[0][0].transcript
        setTranscript(text)
        
        const resp = getResponse(text)
        setResponse(resp)
        speak(resp)
        
        setIsListening(false)
      }

      recognition.onerror = (event: any) => {
        console.log('Error:', event.error)
        setIsListening(false)
      }

      recognition.onend = () => {
        setIsListening(false)
      }

      recognitionRef.current = recognition
      recognition.start()

    } catch (error) {
      console.log('Start error:', error)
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

  return (
    <div className="h-full flex flex-col items-center justify-center space-y-6 p-4">
      <div className="text-center">
        <h2 className="text-2xl font-bold text-white mb-2">Bulletproof Voice Assistant</h2>
        <p className="text-gray-400">Simple, Fast, No Timeouts</p>
      </div>

      {/* Microphone Button */}
      <button
        onClick={isListening ? stopListening : startListening}
        disabled={isProcessing}
        className={`w-24 h-24 rounded-full flex items-center justify-center transition-all ${
          isListening 
            ? 'bg-red-600 animate-pulse' 
            : 'bg-green-600 hover:bg-green-700'
        }`}
      >
        {isListening ? (
          <StopIcon className="w-8 h-8 text-white" />
        ) : (
          <MicrophoneIcon className="w-8 h-8 text-white" />
        )}
      </button>

      {/* Status */}
      <div className="text-center">
        {isListening && (
          <span className="text-orange-400">🎤 Listening...</span>
        )}
      </div>

      {/* Transcript */}
      <div className="w-full max-w-md">
        <div className="bg-white/10 backdrop-blur p-4 rounded-lg">
          <h3 className="text-white font-semibold mb-2">You Said:</h3>
          <p className="text-gray-300 min-h-[50px]">
            {transcript || 'Your speech will appear here...'}
          </p>
        </div>
      </div>

      {/* Response */}
      <div className="w-full max-w-md">
        <div className="bg-white/10 backdrop-blur p-4 rounded-lg">
          <h3 className="text-white font-semibold mb-2">Assistant:</h3>
          <p className="text-gray-300 min-h-[50px]">
            {response || 'Response will appear here...'}
          </p>
        </div>
      </div>

      {/* Features */}
      <div className="text-center text-gray-400 text-sm">
        <p>✅ No API calls</p>
        <p>✅ No timeouts</p>
        <p>✅ Instant responses</p>
        <p>✅ Always works</p>
      </div>
    </div>
  )
}
