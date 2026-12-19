'use client'

import { useState, useEffect, useCallback, useRef } from 'react'
import {
  NewspaperIcon,
  BookmarkIcon,
  ArrowTopRightOnSquareIcon,
  MagnifyingGlassIcon,
  FireIcon,
  GlobeAltIcon,
  BriefcaseIcon,
  CpuChipIcon,
  HeartIcon,
  ClockIcon,
  ArrowPathIcon,
  ExclamationCircleIcon
} from '@heroicons/react/24/outline'
import { motion, AnimatePresence } from 'framer-motion'

interface NewsArticle {
  id: string
  title: string
  description: string
  source: string
  publishedAt: string
  url: string
  urlToImage?: string
  category: string
  readTime: number
  bookmarked: boolean
}

interface NewsWidgetProps {
  addNotification: (message: string) => void
}

import { API_URL as API_BASE, authHeaders } from '@/lib/api'
import { logActivity } from './CommandHistory'

const CATEGORIES = [
  { id: 'general', name: 'General', icon: GlobeAltIcon },
  { id: 'business', name: 'Business', icon: BriefcaseIcon },
  { id: 'technology', name: 'Technology', icon: CpuChipIcon },
  { id: 'health', name: 'Health', icon: HeartIcon },
  { id: 'entertainment', name: 'Entertainment', icon: FireIcon },
  { id: 'sports', name: 'Sports', icon: FireIcon },
  { id: 'science', name: 'Science', icon: CpuChipIcon },
]

export function NewsWidget({ addNotification }: NewsWidgetProps) {
  const [articles, setArticles] = useState<NewsArticle[]>([])
  const [selectedCategory, setSelectedCategory] = useState('general')
  const [searchQuery, setSearchQuery] = useState('')
  const [pendingSearch, setPendingSearch] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [selectedArticle, setSelectedArticle] = useState<NewsArticle | null>(null)
  const [bookmarked, setBookmarked] = useState<Set<string>>(new Set())
  const [totalResults, setTotalResults] = useState(0)
  const abortRef = useRef<AbortController | null>(null)

  // Load on mount and when category changes (without a search query)
  useEffect(() => {
    if (!searchQuery) {
      fetchNews({ category: selectedCategory })
    }
  }, [selectedCategory])

  const fetchNews = useCallback(async (params: { q?: string; category?: string }) => {
    // Cancel any in-flight request
    if (abortRef.current) abortRef.current.abort()
    abortRef.current = new AbortController()

    setLoading(true)
    setError(null)
    setSelectedArticle(null)

    try {
      const url = new URL(`${API_BASE}/api/news`)
      if (params.q) url.searchParams.set('q', params.q)
      if (params.category) url.searchParams.set('category', params.category)

      const res = await fetch(url.toString(), { headers: authHeaders(), signal: abortRef.current.signal })
      const data = await res.json()

      if (!res.ok) {
        setError(data.error || `Error ${res.status}`)
        addNotification(`❌ News error: ${data.error || res.status}`)
        logActivity('news', `News: ${params.q || params.category || 'general'}`, data.error || `HTTP ${res.status}`, 'browser', 0, false)
        return
      }

      const fetchedArticles: NewsArticle[] = (data.articles || []).map((a: any) => ({
        ...a,
        bookmarked: bookmarked.has(a.id),
      }))

      setArticles(fetchedArticles)
      setTotalResults(data.total || fetchedArticles.length)
      addNotification(`✅ Loaded ${fetchedArticles.length} articles${params.q ? ` for "${params.q}"` : ''}`)
    } catch (err: any) {
      if (err.name === 'AbortError') return
      setError('Backend unreachable. Make sure the backend server is running.')
      addNotification('❌ Could not connect to backend for news')
      logActivity('news', `News: ${params.q || params.category || 'general'}`, 'Backend unreachable', 'browser', 0, false)
    } finally {
      setLoading(false)
    }
  }, [bookmarked, addNotification])

  const handleSearch = () => {
    const q = pendingSearch.trim()
    setSearchQuery(q)
    if (q) {
      fetchNews({ q })
    } else {
      fetchNews({ category: selectedCategory })
    }
  }

  const handleCategoryChange = (cat: string) => {
    setSelectedCategory(cat)
    if (!searchQuery) {
      fetchNews({ category: cat })
    }
  }

  const toggleBookmark = (articleId: string) => {
    setBookmarked(prev => {
      const next = new Set(prev)
      if (next.has(articleId)) next.delete(articleId); else next.add(articleId)
      return next
    })
    setArticles(prev => prev.map(a =>
      a.id === articleId ? { ...a, bookmarked: !a.bookmarked } : a
    ))
    const art = articles.find(a => a.id === articleId)
    if (art) addNotification(art.bookmarked ? 'Bookmark removed' : 'Article bookmarked')
  }

  const openArticle = (article: NewsArticle) => {
    setSelectedArticle(article)
  }

  const openInBrowser = (url: string) => {
    if (url && url !== '#') window.open(url, '_blank')
  }

  return (
    <div className="h-full flex flex-col space-y-4">
      {/* Search + Category */}
      <div className="glass-morphism p-5 rounded-xl">
        <h3 className="text-lg font-semibold mb-3 text-purple-300">News</h3>

        {/* Search bar */}
        <div className="flex gap-2 mb-3">
          <div className="flex-1 relative">
            <MagnifyingGlassIcon className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <input
              type="text"
              value={pendingSearch}
              onChange={e => setPendingSearch(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleSearch()}
              placeholder="Search any topic (AI, climate, sports…)"
              className="w-full pl-9 pr-4 py-2.5 bg-slate-800/50 border border-slate-600/50 rounded-xl focus:outline-none focus:ring-2 focus:ring-purple-500 text-white placeholder-slate-400 text-sm"
            />
          </div>
          <button
            onClick={handleSearch}
            disabled={loading}
            className="px-4 py-2.5 bg-gradient-to-r from-blue-600 to-purple-600 rounded-xl hover:from-blue-700 hover:to-purple-700 transition-all font-semibold text-white text-sm disabled:opacity-50 flex items-center gap-1.5"
          >
            {loading ? <ArrowPathIcon className="w-4 h-4 animate-spin" /> : <MagnifyingGlassIcon className="w-4 h-4" />}
            Search
          </button>
          <button
            onClick={() => fetchNews({ category: selectedCategory, q: searchQuery || undefined })}
            disabled={loading}
            className="p-2.5 bg-slate-700/50 hover:bg-slate-700 rounded-xl transition-colors disabled:opacity-50"
            title="Refresh"
          >
            <ArrowPathIcon className={`w-4 h-4 ${loading ? 'animate-spin text-purple-400' : 'text-slate-300'}`} />
          </button>
        </div>

        {/* Category chips */}
        <div className="flex flex-wrap gap-2">
          {CATEGORIES.map(cat => {
            const Icon = cat.icon
            return (
              <button
                key={cat.id}
                onClick={() => handleCategoryChange(cat.id)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs transition-all ${
                  selectedCategory === cat.id && !searchQuery
                    ? 'bg-purple-600/20 text-purple-400 border border-purple-500/30'
                    : 'text-slate-400 hover:text-white hover:bg-slate-700/50'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {cat.name}
              </button>
            )
          })}
        </div>

        {searchQuery && (
          <div className="mt-2 flex items-center gap-2 text-xs text-slate-400">
            <span>Showing results for: <span className="text-purple-300">"{searchQuery}"</span></span>
            <button
              onClick={() => {
                setPendingSearch('')
                setSearchQuery('')
                fetchNews({ category: selectedCategory })
              }}
              className="text-red-400 hover:text-red-300 underline"
            >
              Clear
            </button>
          </div>
        )}
      </div>

      {/* Articles + Preview */}
      <div className="flex-1 grid grid-cols-1 lg:grid-cols-2 gap-4 min-h-0">
        {/* Articles list */}
        <div className="glass-morphism p-5 rounded-xl flex flex-col overflow-hidden">
          <div className="flex items-center justify-between mb-3">
            <h4 className="font-semibold text-purple-300 text-sm capitalize">
              {searchQuery ? `"${searchQuery}"` : selectedCategory} News
            </h4>
            <span className="text-xs text-slate-400">{articles.length} articles</span>
          </div>

          <div className="flex-1 overflow-y-auto space-y-2">
            <AnimatePresence mode="wait">
              {loading ? (
                <motion.div key="loading" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="flex flex-col items-center justify-center py-12">
                  <ArrowPathIcon className="w-8 h-8 text-purple-400 animate-spin mb-3" />
                  <p className="text-slate-400 text-sm">Loading news…</p>
                </motion.div>
              ) : error ? (
                <motion.div key="error" initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex flex-col items-center justify-center py-12 text-red-400">
                  <ExclamationCircleIcon className="w-10 h-10 mb-3 opacity-70" />
                  <p className="text-sm font-semibold mb-1">Failed to load news</p>
                  <p className="text-xs text-center text-red-300">{error}</p>
                  <button
                    onClick={() => fetchNews({ category: selectedCategory, q: searchQuery || undefined })}
                    className="mt-3 px-3 py-1.5 bg-red-600/20 hover:bg-red-600/30 rounded-lg text-xs"
                  >
                    Retry
                  </button>
                </motion.div>
              ) : articles.length === 0 ? (
                <motion.div key="empty" initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex flex-col items-center justify-center py-12 text-slate-500">
                  <NewspaperIcon className="w-10 h-10 mb-3 opacity-40" />
                  <p className="text-sm">No articles found</p>
                </motion.div>
              ) : (
                <motion.div key="list" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
                  {articles.map((article, idx) => (
                    <motion.div
                      key={article.id}
                      initial={{ opacity: 0, y: 10 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: idx * 0.04 }}
                      className={`p-3 rounded-lg cursor-pointer transition-all mb-2 ${
                        selectedArticle?.id === article.id
                          ? 'bg-purple-900/30 ring-1 ring-purple-500/50'
                          : 'bg-slate-800/50 hover:bg-slate-700/50'
                      }`}
                      onClick={() => openArticle(article)}
                    >
                      <div className="flex items-start gap-2">
                        <div className="flex-1 min-w-0">
                          <p className="font-medium text-white text-sm line-clamp-2 mb-1">{article.title}</p>
                          <p className="text-slate-400 text-xs line-clamp-2 mb-1.5">{article.description}</p>
                          <div className="flex items-center gap-2 text-xs text-slate-500">
                            <span className="text-purple-400 font-medium">{article.source}</span>
                            <span>·</span>
                            <ClockIcon className="w-3 h-3" />
                            <span>{article.readTime} min</span>
                            <span>·</span>
                            <span>{article.publishedAt}</span>
                          </div>
                        </div>
                        <button
                          onClick={e => { e.stopPropagation(); toggleBookmark(article.id) }}
                          className={`p-1.5 rounded transition-colors flex-shrink-0 ${
                            bookmarked.has(article.id)
                              ? 'bg-yellow-600/20 text-yellow-400'
                              : 'text-slate-500 hover:text-slate-300 hover:bg-slate-700'
                          }`}
                        >
                          <BookmarkIcon className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </motion.div>
                  ))}
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </div>

        {/* Article Preview */}
        <div className="glass-morphism p-5 rounded-xl flex flex-col overflow-hidden">
          <div className="flex items-center justify-between mb-3">
            <h4 className="font-semibold text-purple-300 text-sm">Article Preview</h4>
            {selectedArticle && selectedArticle.url !== '#' && (
              <button
                onClick={() => openInBrowser(selectedArticle.url)}
                className="p-1.5 bg-slate-700/50 hover:bg-slate-600/50 rounded-lg transition-colors flex items-center gap-1 text-xs text-slate-300"
              >
                <ArrowTopRightOnSquareIcon className="w-3.5 h-3.5" />
                Open
              </button>
            )}
          </div>

          <div className="flex-1 bg-slate-800/50 rounded-lg p-4 overflow-y-auto min-h-0">
            {selectedArticle ? (
              <div>
                {/* Article image */}
                {selectedArticle.urlToImage ? (
                  <img
                    src={selectedArticle.urlToImage}
                    alt={selectedArticle.title}
                    className="w-full h-40 object-cover rounded-lg mb-4"
                    onError={e => { (e.target as HTMLImageElement).style.display = 'none' }}
                  />
                ) : (
                  <div className="w-full h-32 bg-gradient-to-br from-purple-600/20 to-pink-600/20 rounded-lg mb-4 flex items-center justify-center">
                    <NewspaperIcon className="w-12 h-12 text-purple-400" />
                  </div>
                )}

                <h3 className="text-base font-bold text-white mb-2">{selectedArticle.title}</h3>
                <div className="flex items-center gap-2 text-xs text-slate-400 mb-3">
                  <span className="text-purple-400 font-medium">{selectedArticle.source}</span>
                  <span>·</span>
                  <span>{selectedArticle.publishedAt}</span>
                  <span>·</span>
                  <span>{selectedArticle.readTime} min read</span>
                </div>

                <p className="text-slate-300 text-sm leading-relaxed mb-4">{selectedArticle.description}</p>

                {selectedArticle.url && selectedArticle.url !== '#' && (
                  <button
                    onClick={() => openInBrowser(selectedArticle.url)}
                    className="flex items-center gap-2 px-4 py-2 bg-gradient-to-r from-blue-600 to-purple-600 rounded-lg text-white text-sm hover:from-blue-700 hover:to-purple-700 transition-all"
                  >
                    <ArrowTopRightOnSquareIcon className="w-4 h-4" />
                    Read Full Article
                  </button>
                )}
              </div>
            ) : (
              <div className="flex flex-col items-center justify-center h-full text-slate-500">
                <NewspaperIcon className="w-12 h-12 mb-3 opacity-40" />
                <p className="text-sm">Select an article to preview</p>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
