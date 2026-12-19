import './globals.css'
import { Inter, Sora } from 'next/font/google'
import { Toaster } from 'react-hot-toast'
import { AuthProvider } from '@/contexts/AuthContext'
import { SettingsProvider } from '@/contexts/SettingsContext'

const inter = Inter({ subsets: ['latin', 'latin-ext', 'cyrillic', 'cyrillic-ext', 'greek', 'greek-ext', 'vietnamese'] })
const sora = Sora({ subsets: ['latin'], weight: ['400', '600'], variable: '--font-sora' })

export const metadata = {
  title: 'ARVOS',
  description: 'Advanced AI Assistant with Voice Control – MARK I',
  keywords: 'AI assistant, voice control, automation, productivity',
  author: 'ARVOS Team',
  viewport: 'width=device-width, initial-scale=1',
  charset: 'utf-8',
  icons: {
    icon: [
      { url: '/brand/favicon.svg', type: 'image/svg+xml' },
    ],
    shortcut: '/brand/favicon.svg',
    apple: '/brand/favicon.svg',
  },
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en" className={`dark ${sora.variable}`} style={{ fontFamily: 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif' }}>
      <head>
        <meta charSet="utf-8" />
        <meta httpEquiv="Content-Type" content="text/html; charset=utf-8" />
      </head>
      <body className={inter.className} style={{ fontFamily: 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif' }}>
        <AuthProvider>
          <SettingsProvider>
            <div className="app-shell-bg min-h-screen">
              {/* Aurora background layers */}
              <div className="aurora-bg" aria-hidden="true">
                <div className="aurora-layer-3" />
              </div>
              {children}
            </div>
          </SettingsProvider>
        </AuthProvider>
        <Toaster
          position="top-right"
          toastOptions={{
            duration: 3000,
            style: {
              background: 'rgba(30, 41, 59, 0.95)',
              color: '#f1f5f9',
              border: '1px solid rgba(147, 51, 234, 0.3)',
              boxShadow: '0 0 20px rgba(147, 51, 234, 0.2)',
              backdropFilter: 'blur(10px)',
              borderRadius: '12px',
              fontSize: '14px',
              fontWeight: '500',
              padding: '12px 16px',
            },
            success: {
              iconTheme: {
                primary: '#10b981',
                secondary: '#f1f5f9',
              },
              style: {
                background: 'rgba(16, 185, 129, 0.1)',
                color: '#f1f5f9',
                border: '1px solid rgba(16, 185, 129, 0.3)',
                boxShadow: '0 0 20px rgba(16, 185, 129, 0.2)',
              },
            },
            error: {
              iconTheme: {
                primary: '#ef4444',
                secondary: '#f1f5f9',
              },
              style: {
                background: 'rgba(239, 68, 68, 0.1)',
                color: '#f1f5f9',
                border: '1px solid rgba(239, 68, 68, 0.3)',
                boxShadow: '0 0 20px rgba(239, 68, 68, 0.2)',
              },
            },
            loading: {
              iconTheme: {
                primary: '#8b5cf6',
                secondary: '#f1f5f9',
              },
              style: {
                background: 'rgba(139, 92, 246, 0.1)',
                color: '#f1f5f9',
                border: '1px solid rgba(139, 92, 246, 0.3)',
                boxShadow: '0 0 20px rgba(139, 92, 246, 0.2)',
              },
            },
          }}
        />
      </body>
    </html>
  )
}
