'use client'

import { useState, useRef, useEffect } from 'react'
import { API_URL } from '@/lib/api'
import { MicrophoneIcon, StopIcon } from '@heroicons/react/24/outline'
import toast from 'react-hot-toast'

interface VoiceAssistantInstantProps {
  isListening: boolean
  setIsListening: (listening: boolean) => void
  isProcessing: boolean
  setIsProcessing: (processing: boolean) => void
}

export function VoiceAssistantInstant({ 
  isListening, 
  setIsListening, 
  isProcessing, 
  setIsProcessing
}: VoiceAssistantInstantProps) {
  const [transcript, setTranscript] = useState('')
  const [response, setResponse] = useState('')
  const [isSupported, setIsSupported] = useState(false)
  const [usingLocal, setUsingLocal] = useState(false)

  const recognitionRef = useRef<any>(null)

  // Local knowledge base for instant responses
  const localResponses = {
    greetings: {
      patterns: ['hello', 'hi', 'hey', 'good morning', 'good afternoon', 'good evening'],
      responses: [
        "Hello! I'm your AI assistant. How can I help you today?",
        "Hi there! What can I do for you?",
        "Hey! Ready to assist you with anything you need."
      ]
    },
    time: {
      patterns: ['what time', 'current time', 'time now'],
      response: () => {
        const now = new Date()
        return `The current time is ${now.toLocaleTimeString()}.`
      }
    },
    date: {
      patterns: ['what date', 'today date', 'current date'],
      response: () => {
        const now = new Date()
        return `Today's date is ${now.toLocaleDateString()}.`
      }
    },
    weather: {
      patterns: ['weather', 'temperature', 'rain', 'sunny'],
      responses: [
        "I can't check real-time weather right now, but you can check a weather app for accurate information.",
        "Weather information requires internet access. Try checking your local weather service."
      ]
    },
    help: {
      patterns: ['help', 'what can you do', 'how do you work'],
      responses: [
        "I'm your AI voice assistant! I can answer questions, help with tasks, and have conversations. Just speak clearly and I'll respond.",
        "I can help with various tasks like answering questions, providing information, and having conversations. Just ask me anything!"
      ]
    },
    name: {
      patterns: ['what is your name', 'who are you', 'your name'],
      responses: [
        "I'm your AI voice assistant, ready to help you with anything you need.",
        "I'm an AI assistant designed to help you through voice commands."
      ]
    },
    thanks: {
      patterns: ['thank', 'thanks', 'appreciate'],
      responses: [
        "You're welcome! Happy to help.",
        "No problem! Is there anything else I can assist you with?",
        "My pleasure! Let me know if you need anything else."
      ]
    },
    bye: {
      patterns: ['bye', 'goodbye', 'see you', 'exit'],
      responses: [
        "Goodbye! Have a great day!",
        "See you later! Feel free to come back anytime.",
        "Bye! Take care and talk to you soon!"
      ]
    },
    programming: {
      patterns: ['programming', 'code', 'javascript', 'python', 'react'],
      responses: [
        "Programming is a great skill! I can help with coding questions, explain concepts, or discuss programming languages.",
        "I love talking about programming! Whether it's web development, algorithms, or specific languages, I'm here to help."
      ]
    },
    general: {
      patterns: [], // fallback
      responses: [
        "That's interesting! Tell me more about that.",
        "I understand. Could you elaborate on that?",
        "That's a great question! Let me think about that.",
        "I hear you! What would you like to know about this topic?",
        "Thanks for sharing! How can I help you with this?"
      ]
    }
  }

  // Check browser support
  useEffect(() => {
    const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
    const hasSpeechSynthesis = 'speechSynthesis' in window
    
    setIsSupported(!!SpeechRecognition && hasSpeechSynthesis)
  }, [])

  // Instant local response generation
  const getLocalResponse = (message: string): string => {
    const lowerMessage = message.toLowerCase().trim()
    
    // Check each category
    for (const [category, data] of Object.entries(localResponses)) {
      if (category === 'general') continue // skip fallback
      
      const patterns = (data as any).patterns || []
      const matched = patterns.some((pattern: string) => 
        lowerMessage.includes(pattern)
      )
      
      if (matched) {
        if (typeof (data as any).response === 'function') {
          return (data as any).response()
        }
        
        const responses = (data as any).responses || []
        return responses[Math.floor(Math.random() * responses.length)]
      }
    }
    
    // Fallback to general responses
    const generalResponses = localResponses.general.responses
    return generalResponses[Math.floor(Math.random() * generalResponses.length)]
  }

  // Instant text-to-speech
  const speak = (text: string) => {
    try {
      if (!window.speechSynthesis) return

      window.speechSynthesis.cancel()
      const utterance = new SpeechSynthesisUtterance(text)
      utterance.rate = 1
      utterance.volume = 0.8
      window.speechSynthesis.speak(utterance)
    } catch (error) {
      console.error('Speech error:', error)
    }
  }

  // Ultra-fast API call with instant fallback
  const callAPI = async (message: string) => {
    // First, give instant local response
    const instantResponse = getLocalResponse(message)
    setResponse(instantResponse)
    speak(instantResponse)
    setUsingLocal(true)

    // Then try API in background (non-blocking)
    try {
      const controller = new AbortController()
      const timeoutId = setTimeout(() => controller.abort(), 3000) // 3 second timeout

      const response = await fetch(`${API_URL}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message }),
        signal: controller.signal
      })

      clearTimeout(timeoutId)

      if (response.ok) {
        const data = await response.json()
        const aiResponse = data.reply || data.response

        if (aiResponse && aiResponse.trim() && aiResponse !== instantResponse) {
          // Update with better API response
          setResponse(aiResponse)
          speak(aiResponse)
          setUsingLocal(false)
        }
      }
    } catch (error) {
      // API failed, but user already got instant response
      console.log('API failed, using local response:', error)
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
      recognition.maxAlternatives = 1

      // Auto-stop after 8 seconds
      const stopTimeout = setTimeout(() => {
        if (recognitionRef.current === recognition) {
          recognition.stop()
          toast('Listening stopped - please try again')
          setIsListening(false)
        }
      }, 8000)

      recognition.onstart = () => {
        setIsListening(true)
        setUsingLocal(false)
      }

      recognition.onresult = (event: any) => {
        clearTimeout(stopTimeout)
        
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
        clearTimeout(stopTimeout)
        console.error('Speech error:', event.error)
        setIsListening(false)
        
        if (event.error === 'no-speech') {
          toast('No speech detected')
        } else if (event.error === 'not-allowed') {
          toast.error('Microphone permission denied')
        } else {
          toast.error('Speech recognition error')
        }
      }

      recognition.onend = () => {
        clearTimeout(stopTimeout)
        setIsListening(false)
      }

      recognitionRef.current = recognition
      recognition.start()
      
    } catch (error) {
      console.error('Start error:', error)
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

  return (
    <div className="h-full flex flex-col space-y-4 p-4">
      {/* Status */}
      <div className="text-center">
        {isListening && (
          <span className="text-orange-400 animate-pulse">🎤 Listening...</span>
        )}
        {isProcessing && (
          <span className="text-blue-400 animate-pulse">⚡ Processing...</span>
        )}
        {usingLocal && (
          <span className="text-green-400 text-sm">🚀 Instant Response</span>
        )}
      </div>

      {/* Main Control */}
      <div className="flex justify-center">
        <button
          onClick={isListening ? stopListening : startListening}
          disabled={isProcessing}
          className={`w-20 h-20 rounded-full flex items-center justify-center transition-all ${
            isListening 
              ? 'bg-red-600 hover:bg-red-700 animate-pulse' 
              : isProcessing
                ? 'bg-gray-600 cursor-not-allowed'
                : 'bg-green-600 hover:bg-green-700'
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

      {/* Features */}
      <div className="text-center text-gray-400 text-sm space-y-1">
        <p>🚀 Instant Responses - No Timeouts!</p>
        <p>🎯 Smart Local Knowledge Base</p>
        <p>⚡ Background API Enhancement</p>
      </div>
    </div>
  )
}
