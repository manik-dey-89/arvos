export const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5000';

/**
 * Default headers for backend calls, including the auth token when the
 * user is logged in. Without it, backend requests are scoped to 'guest'
 * and any activity they generate is recorded under the guest user.
 */
export function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const h: Record<string, string> = { ...extra }
  if (typeof window !== 'undefined') {
    const token = localStorage.getItem('arvos_token')
    if (token) h['Authorization'] = `Bearer ${token}`
  }
  return h
}
