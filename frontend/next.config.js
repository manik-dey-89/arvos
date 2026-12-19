/** @type {import('next').NextConfig} */
const nextConfig = {
  experimental: {
    appDir: true,
  },
  images: {
    domains: ['localhost'],
  },
  env: {
    CUSTOM_KEY: process.env.CUSTOM_KEY || '',
  },
  webpack: (config, { isServer }) => {
    if (!isServer) {
      // face-api.js depends on node-only packages — tell webpack to ignore them in browser builds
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
      // Mark face-api.js as external on server (it's dynamically imported in browser only)
      config.externals = config.externals || []
      config.externals.push({
        'face-api.js': 'commonjs face-api.js',
      })
    }
    return config
  },
}

module.exports = nextConfig
