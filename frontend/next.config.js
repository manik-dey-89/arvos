/** @type {import('next').NextConfig} */
const nextConfig = {
  images: {
    domains: ['localhost', 'render.com', 'onrender.com'],
    remotePatterns: [
      { protocol: 'https', hostname: '**.onrender.com' },
      { protocol: 'https', hostname: '**.render.com' },
    ],
  },
  env: {
    CUSTOM_KEY: process.env.CUSTOM_KEY || '',
  },
  webpack: (config, { isServer }) => {
    if (!isServer) {
      config.resolve = config.resolve || {}
      config.resolve.fallback = config.resolve.fallback || {}
      config.resolve.fallback.fs = false
      config.resolve.fallback.path = false
      config.resolve.fallback.encoding = false
      config.resolve.fallback.http = false
      config.resolve.fallback.https = false
      config.resolve.fallback.stream = false
      config.resolve.fallback.zlib = false
      config.resolve.fallback.url = false
    }
    if (isServer) {
      config.externals = config.externals || []
      config.externals.push({
        'face-api.js': 'commonjs face-api.js',
      })
    }
    return config
  },
}

module.exports = nextConfig
