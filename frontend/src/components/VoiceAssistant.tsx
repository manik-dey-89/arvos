'use client'

import { useState, useRef, useEffect, useCallback } from 'react'
import { API_URL } from '@/lib/api'
import { 
  MicrophoneIcon, 
  StopIcon, 
  SpeakerWaveIcon,
  Cog6ToothIcon
} from '@heroicons/react/24/outline'
import { motion } from 'framer-motion'
import toast from 'react-hot-toast'

interface VoiceAssistantProps {
  isListening: boolean
  setIsListening: (listening: boolean) => void
  isProcessing: boolean
  setIsProcessing: (processing: boolean) => void
}

export function VoiceAssistant({ 
  isListening, 
  setIsListening, 
  isProcessing, 
  setIsProcessing
}: VoiceAssistantProps) {
  const [transcript, setTranscript] = useState('')
  const [response, setResponse] = useState('')
  const [isSpeaking, setIsSpeaking] = useState(false)
  const [audioLevel, setAudioLevel] = useState(0)
  const [selectedVoiceIndex, setSelectedVoiceIndex] = useState<number>(-1)
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([])
  const [volume, setVolume] = useState(0.9)
  const [rate, setRate] = useState(175)
  const [voiceStyle, setVoiceStyle] = useState('polite')
  const [showVoiceList, setShowVoiceList] = useState(false)

  const voiceStyles = [
    { id: 'polite', name: 'Polite', rate: 130, volume: 0.9, pitch: 1.0 },
    { id: 'friendly', name: 'Friendly', rate: 140, volume: 0.85, pitch: 1.02 },
    { id: 'casual', name: 'Casual', rate: 150, volume: 0.8, pitch: 0.98 },
    { id: 'professional', name: 'Professional', rate: 125, volume: 0.85, pitch: 1.0 },
    { id: 'excited', name: 'Excited', rate: 165, volume: 0.9, pitch: 1.08 },
    { id: 'calm', name: 'Calm', rate: 110, volume: 0.75, pitch: 0.95 }
  ]

  const recognitionRef = useRef<any>(null)
  const audioContextRef = useRef<AudioContext | null>(null)
  const analyserRef = useRef<AnalyserNode | null>(null)
  const mediaStreamRef = useRef<MediaStream | null>(null)
  const animationFrameRef = useRef<number | null>(null)
  const restartTimeoutRef = useRef<NodeJS.Timeout | null>(null)

  useEffect(() => {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      const loadVoices = () => {
        const availableVoices = window.speechSynthesis.getVoices()
        setVoices(availableVoices)
      }

      loadVoices()
      if (window.speechSynthesis.onvoiceschanged !== undefined) {
        window.speechSynthesis.onvoiceschanged = loadVoices
      }
    }
  }, [])

  useEffect(() => {
    if (typeof window !== 'undefined') {
      audioContextRef.current = new (window.AudioContext || (window as any).webkitAudioContext)()
      analyserRef.current = audioContextRef.current.createAnalyser()
      analyserRef.current.fftSize = 128
    }

    return () => {
      cleanup()
    }
  }, [])

  const cleanup = useCallback(() => {
    if (animationFrameRef.current) {
      cancelAnimationFrame(animationFrameRef.current)
    }
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach(track => track.stop())
    }
    if (restartTimeoutRef.current) {
      clearTimeout(restartTimeoutRef.current)
    }
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop()
      } catch (e) {}
      recognitionRef.current = null
    }
  }, [])

  const updateAudioLevel = useCallback(() => {
    if (!analyserRef.current || !mediaStreamRef.current) return

    const dataArray = new Uint8Array(analyserRef.current.frequencyBinCount)
    analyserRef.current.getByteFrequencyData(dataArray)
    const average = dataArray.reduce((sum, value) => sum + value, 0) / dataArray.length
    setAudioLevel(average / 255)

    animationFrameRef.current = requestAnimationFrame(updateAudioLevel)
  }, [])

  const speakChunk = useCallback((text: string, onEnd?: () => void) => {
    if (typeof window === 'undefined' || !window.speechSynthesis) {
      console.error('Speech synthesis not supported')
      if (onEnd) onEnd()
      return
    }

    const utterance = new SpeechSynthesisUtterance(text)
    
    // Apply voice style AND manual controls
    const styleSettings = voiceStyles.find(s => s.id === voiceStyle)
    if (styleSettings) {
      // Combine style settings with manual slider adjustments
      utterance.rate = (styleSettings.rate / 100) * (rate / 175) // Normalize around default 175
      utterance.volume = styleSettings.volume * volume
      utterance.pitch = styleSettings.pitch
    } else {
      // Fallback to manual controls
      utterance.rate = rate / 100
      utterance.volume = volume
      utterance.pitch = 1.0
    }

    let voice = null
    
    if (selectedVoiceIndex >= 0 && selectedVoiceIndex < voices.length) {
      voice = voices[selectedVoiceIndex]
    } else {
      const preferredVoices = voices.filter(v => {
        const name = v.name.toLowerCase()
        return (
          name.includes('zira') || 
          name.includes('samantha') || 
          name.includes('victoria') || 
          name.includes('karen') ||
          name.includes('david') || 
          name.includes('daniel') || 
          name.includes('alex')
        )
      })

      if (preferredVoices.length > 0) {
        voice = preferredVoices[0]
      } else {
        const englishVoices = voices.filter(v => v.lang.startsWith('en'))
        if (englishVoices.length > 0) {
          voice = englishVoices[0]
        } else if (voices.length > 0) {
          voice = voices[0]
        }
      }
    }

    if (voice) {
      utterance.voice = voice
      console.log('Using voice:', voice.name, voice.lang, 'Style:', voiceStyle)
    }

    utterance.onstart = () => {
      setIsSpeaking(true)
      if (recognitionRef.current) {
        recognitionRef.current.stop()
      }
    }

    utterance.onend = () => {
      setIsSpeaking(false)
      if (onEnd) onEnd()
      setTimeout(() => restartListening(), 100)
    }

    utterance.onerror = (event) => {
      console.error('Speech error:', event)
      setIsSpeaking(false)
      if (onEnd) onEnd()
      setTimeout(() => restartListening(), 100)
    }

    window.speechSynthesis.speak(utterance)
  }, [voices, selectedVoiceIndex, voiceStyle, voiceStyles, volume, rate])

  const restartListening = useCallback(() => {
    if (!isListening || isProcessing || isSpeaking) return
    
    if (restartTimeoutRef.current) {
      clearTimeout(restartTimeoutRef.current)
    }

    restartTimeoutRef.current = setTimeout(() => {
      if (recognitionRef.current && !isProcessing && !isSpeaking) {
        try {
          recognitionRef.current.start()
          console.log('Recognition restarted')
        } catch (e) {
          console.error('Failed to restart recognition:', e)
          initializeRecognition()
        }
      }
    }, 200)
  }, [isListening, isProcessing, isSpeaking])

  const callBackendAPI = useCallback(async (message: string) => {
    try {
      setIsProcessing(true)
      setResponse('')
      toast.loading('Processing...', { id: 'processing' })
      
      const response = await fetch(`${API_URL}/api/chat/stream`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ message })
      })

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`)
      }

      const reader = response.body?.getReader()
      const decoder = new TextDecoder()
      let fullContent = ''
      let hasStartedSpeaking = false

      if (reader) {
        while (true) {
          const { done, value } = await reader.read()
          if (done) break
          
          const chunk = decoder.decode(value)
          const lines = chunk.split('\n')
          
          for (const line of lines) {
            if (line.startsWith('data: ')) {
              try {
                const data = JSON.parse(line.slice(6))
                if (data.content) {
                  fullContent += data.content
                  setResponse(fullContent)
                  
                  if (!hasStartedSpeaking && (fullContent.length > 100 || /[.!?]/.test(fullContent))) {
                    hasStartedSpeaking = true
                  }
                }
                if (data.done) {
                  break
                }
              } catch {
                continue
              }
            }
          }
        }
        
        if (fullContent.trim()) {
          speakChunk(fullContent)
          toast.success('Response received', { id: 'processing' })
        }
      }
    } catch (error) {
      console.error('Streaming API Error:', error)
      toast.error('Connection error', { id: 'processing' })
    } finally {
      setIsProcessing(false)
    }
  }, [speakChunk])

  const initializeRecognition = useCallback(() => {
    if (typeof window === 'undefined') return

    try {
      const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
      
      if (!SpeechRecognition) {
        toast.error('Speech recognition not supported')
        return
      }

      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop()
        } catch (e) {}
        recognitionRef.current = null
      }

      const recognition = new SpeechRecognition()
      
      recognition.continuous = true
      recognition.interimResults = true
      recognition.lang = 'en-US'
      recognition.maxAlternatives = 1

      recognition.onstart = () => {
        console.log('Recognition started')
        setIsListening(true)
        
        navigator.mediaDevices.getUserMedia({ audio: true })
          .then(stream => {
            mediaStreamRef.current = stream
            const source = audioContextRef.current?.createMediaStreamSource(stream)
            if (source && analyserRef.current) {
              source.connect(analyserRef.current)
              updateAudioLevel()
            }
          })
          .catch(err => console.error('Mic error:', err))
      }

      recognition.onresult = (event: any) => {
        let finalTranscript = ''
        let interimTranscript = ''

        for (let i = event.resultIndex; i < event.results.length; i++) {
          const result = event.results[i]
          if (result.isFinal) {
            finalTranscript += result[0].transcript
          } else {
            interimTranscript += result[0].transcript
          }
        }

        if (finalTranscript) {
          setTranscript(finalTranscript)
          
          const lowerText = finalTranscript.toLowerCase().trim()
          if (lowerText.includes('stop') || lowerText.includes('stop listening')) {
            stopListening()
            return
          }
          
          toast.success(`You said: ${finalTranscript}`)
          callBackendAPI(finalTranscript)
        } else if (interimTranscript) {
          setTranscript(interimTranscript)
        }
      }

      recognition.onerror = (event: any) => {
        console.error('Recognition error:', event.error)
        setIsListening(false)
        
        if (event.error !== 'aborted') {
          setTimeout(() => {
            if (isListening) {
              initializeRecognition()
              startListening()
            }
          }, 1000)
        }
      }

      recognition.onend = () => {
        console.log('Recognition ended')
        setIsListening(false)
        
        if (isListening && !isProcessing && !isSpeaking) {
          restartListening()
        }
      }

      recognitionRef.current = recognition
      
    } catch (error) {
      console.error('Error initializing recognition:', error)
      toast.error('Failed to initialize speech recognition')
    }
  }, [isListening, isProcessing, isSpeaking, callBackendAPI, updateAudioLevel])

  const startListening = useCallback(() => {
    if (isProcessing || isSpeaking) {
      toast.error('Cannot start while processing or speaking')
      return
    }

    if (!recognitionRef.current) {
      initializeRecognition()
    }

    if (recognitionRef.current) {
      try {
        recognitionRef.current.start()
      } catch (e) {
        console.error('Failed to start recognition:', e)
        initializeRecognition()
        setTimeout(() => startListening(), 500)
      }
    }
  }, [isProcessing, isSpeaking, initializeRecognition])

  const stopListening = useCallback(() => {
    console.log('Manually stopping recognition')
    
    if (restartTimeoutRef.current) {
      clearTimeout(restartTimeoutRef.current)
      restartTimeoutRef.current = null
    }

    setIsListening(false)
    
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop()
      } catch (e) {}
      recognitionRef.current = null
    }
    
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach(track => track.stop())
      mediaStreamRef.current = null
    }
    
    if (animationFrameRef.current) {
      cancelAnimationFrame(animationFrameRef.current)
    }
    setAudioLevel(0)
    
    toast.success('Voice recognition stopped')
  }, [])

  const stopSpeaking = useCallback(() => {
    if (typeof window !== 'undefined' && window.speechSynthesis) {
      window.speechSynthesis.cancel()
      setIsSpeaking(false)
      setTimeout(() => restartListening(), 100)
    }
  }, [restartListening])

  useEffect(() => {
    initializeRecognition()
    
    return () => {
      cleanup()
    }
  }, [initializeRecognition, cleanup])

  return (
    <div className="h-full flex flex-col space-y-6">
      <div className="bg-white/5 backdrop-blur-xl border border-white/10 p-8 rounded-2xl relative overflow-visible shadow-2xl shadow-orange-500/20">
        <div className="flex justify-center mb-8">
          <div className="relative">
            <div className={`w-32 h-32 rounded-full flex items-center justify-center transition-all duration-300 shadow-2xl ${
              isListening 
                ? 'bg-gradient-to-br from-orange-600 to-amber-500 animate-pulse shadow-orange-500/40' 
                : isProcessing 
                  ? 'bg-gradient-to-br from-orange-500 to-amber-500 animate-pulse shadow-orange-500/30'
                  : 'bg-gradient-to-br from-orange-600 to-amber-600 hover:scale-105 shadow-orange-500/30'
            }`}>
              {isListening ? (
                <MicrophoneIcon className="w-16 h-16 text-white animate-bounce" />
              ) : isProcessing ? (
                <div className="typing-indicator">
                  <span></span>
                  <span></span>
                  <span></span>
                </div>
              ) : (
                <MicrophoneIcon className="w-16 h-16 text-white hover:scale-110 transition-transform" />
              )}
            </div>
            
            {isListening && (
              <div className="absolute inset-0 rounded-full border-4 border-orange-400 opacity-50 animate-pulse">
                <motion.div
                  className="absolute inset-0 rounded-full border-4 border-orange-400"
                  style={{ scale: 1 + audioLevel * 0.3 }}
                  animate={{ scale: [1, 1 + audioLevel * 0.3, 1] }}
                  transition={{ duration: 0.5, repeat: Infinity }}
                />
              </div>
            )}
          </div>
        </div>

        <div className="text-center relative z-10">
          <button
            onClick={isListening ? stopListening : startListening}
            disabled={isProcessing}
            className={`px-8 py-4 rounded-xl font-semibold transition-all duration-300 transform hover:scale-105 shadow-lg ${
              isProcessing
                ? 'bg-gray-600 cursor-not-allowed'
                : isListening
                  ? 'bg-gradient-to-br from-orange-600 to-amber-500 animate-pulse shadow-orange-500/40'
                  : 'bg-gradient-to-br from-orange-600 to-amber-600 hover:shadow-xl shadow-orange-500/40'
            }`}
          >
            <span className="flex items-center gap-2">
              {isProcessing ? (
                <div className="typing-indicator mr-2">
                  <span></span>
                  <span></span>
                  <span></span>
                </div>
              ) : isListening ? (
                <StopIcon className="w-5 h-5 animate-bounce" />
              ) : (
                <MicrophoneIcon className="w-5 h-5" />
              )}
              {isProcessing ? 'Processing...' : isListening ? 'Stop Listening' : 'Start Listening'}
            </span>
          </button>
        </div>

        <div className="mt-4 text-center">
          <div className="text-sm text-slate-400">
            {isListening && '🎤 Listening...'}
            {isProcessing && '⚡ Processing...'}
            {isSpeaking && '🔊 Speaking...'}
            {!isListening && !isProcessing && !isSpeaking && '⏸️ Ready'}
          </div>
        </div>
      </div>

      {transcript && (
        <div className="bg-white/5 backdrop-blur-xl border border-white/10 p-4 rounded-xl">
          <h3 className="text-sm font-semibold text-orange-400 mb-2">You said:</h3>
          <p className="text-white">{transcript}</p>
        </div>
      )}

      {response && (
        <div className="bg-white/5 backdrop-blur-xl border border-white/10 p-4 rounded-xl">
          <h3 className="text-sm font-semibold text-amber-400 mb-2">ARVOS Response:</h3>
          <p className="text-white">{response}</p>
          {isSpeaking && (
            <div className="flex items-center gap-2 mt-2">
              <SpeakerWaveIcon className="w-4 h-4 text-amber-400 animate-pulse" />
              <span className="text-sm text-amber-400">Speaking...</span>
            </div>
          )}
        </div>
      )}

      <div className="bg-white/5 backdrop-blur-xl border border-white/10 p-6 rounded-xl space-y-4">
        <h3 className="text-lg font-semibold text-orange-400 mb-4">Voice Controls</h3>
        
        <div className="space-y-2">
          <label className="text-sm text-slate-300">Voice Style:</label>
          <div className="max-h-40 overflow-y-auto bg-slate-800 border border-slate-700 rounded-lg p-2">
            {voiceStyles.map((style) => (
              <button
                key={style.id}
                onClick={() => setVoiceStyle(style.id)}
                className={`w-full text-left px-3 py-2 rounded-md text-sm font-medium transition-all mb-1 ${
                  voiceStyle === style.id
                    ? 'bg-orange-600 text-white'
                    : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
                }`}
              >
                {style.name}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-2">
          <label className="text-sm text-slate-300">Voice:</label>
          <div className="relative">
            <button
              onClick={() => setShowVoiceList(!showVoiceList)}
              className="w-full px-4 py-2 bg-slate-700 text-slate-200 rounded-lg text-left flex justify-between items-center"
            >
              <span>
                {selectedVoiceIndex >= 0 && selectedVoiceIndex < voices.length
                  ? `${voices[selectedVoiceIndex].name} (${voices[selectedVoiceIndex].lang})`
                  : 'Select Voice...'}
              </span>
              <Cog6ToothIcon className="w-4 h-4" />
            </button>
            {showVoiceList && (
              <div className="absolute z-10 w-full mt-1 max-h-60 overflow-y-auto bg-slate-800 border border-slate-700 rounded-lg shadow-xl">
                {voices.map((voice, index) => (
                  <button
                    key={index}
                    onClick={() => {
                      setSelectedVoiceIndex(index)
                      setShowVoiceList(false)
                      const testUtterance = new SpeechSynthesisUtterance("Hello! This is my voice.")
                      testUtterance.voice = voice
                      testUtterance.rate = 1.3
                      window.speechSynthesis.speak(testUtterance)
                    }}
                    className={`w-full px-4 py-2 text-left text-sm transition-colors ${
                      selectedVoiceIndex === index
                        ? 'bg-orange-600 text-white'
                        : 'text-slate-300 hover:bg-slate-700'
                    }`}
                  >
                    {voice.name} ({voice.lang})
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="space-y-2">
          <label className="text-sm text-slate-300">Volume: {Math.round(volume * 100)}%</label>
          <input
            type="range"
            min="0"
            max="1"
            step="0.1"
            value={volume}
            onChange={(e) => setVolume(parseFloat(e.target.value))}
            className="w-full"
          />
        </div>

        <div className="space-y-2">
          <label className="text-sm text-slate-300">Speech Rate: {rate}</label>
          <input
            type="range"
            min="50"
            max="300"
            step="10"
            value={rate}
            onChange={(e) => setRate(parseInt(e.target.value))}
            className="w-full"
          />
        </div>

        <div className="flex gap-2">
          <button
            onClick={stopSpeaking}
            disabled={!isSpeaking}
            className="px-4 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 disabled:opacity-50 disabled:cursor-not-allowed transition-all"
          >
            Stop Speaking
          </button>
          <button
            onClick={stopListening}
            disabled={!isListening}
            className="px-4 py-2 bg-slate-600 text-white rounded-lg hover:bg-slate-700 disabled:opacity-50 disabled:cursor-not-allowed transition-all"
          >
            Stop Listening
          </button>
        </div>
      </div>

      <div className="bg-white/5 backdrop-blur-xl border border-white/10 p-6 rounded-xl space-y-4">
        <h3 className="text-lg font-semibold text-orange-400 mb-4">Quick Voice Commands</h3>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {[
            'What time is it?',
            'Tell me weather',
            'Play some music',
            'Open YouTube',
            'Read the news',
            'Launch Chrome',
            'Scan a file',
            'Remember this'
          ].map((command, index) => (
            <button
              key={index}
              onClick={() => {
                setTranscript(command)
                toast.success(`Command set: ${command}`)
                callBackendAPI(command)
              }}
              className="px-3 py-2 bg-gradient-to-br from-orange-600/20 to-amber-500/20 hover:from-orange-600/30 hover:to-amber-500/30 border border-white/10 hover:border-orange-500/30 rounded-xl text-sm transition-all duration-300 hover:scale-105 hover:shadow-lg hover:shadow-orange-500/20 text-white"
            >
              {command}
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
