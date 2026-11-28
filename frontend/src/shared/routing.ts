/**
 * BreatheWise Safe Navigation & Routing Helpers
 *
 * Ensures returnTo redirect parameters are strictly internal application routes.
 * Rejects open redirects, protocol-relative URLs, javascript: injection, and path traversal.
 */

/**
 * Validates and sanitizes a post-authentication redirect path.
 *
 * Test cases / invariants:
 * - "/planner" -> "/planner" (allowed)
 * - "/planner?x=1" -> "/planner?x=1" (allowed)
 * - "/household/admin?fixture=1" -> "/household/admin?fixture=1" (allowed)
 * - "//evil.com" -> "/dashboard" (rejected)
 * - "https://evil.com" -> "/dashboard" (rejected)
 * - "http://evil.com" -> "/dashboard" (rejected)
 * - "javascript:alert(1)" -> "/dashboard" (rejected)
 * - "/\\evil.com" -> "/dashboard" (rejected)
 * - "\\\\evil.com" -> "/dashboard" (rejected)
 * - "" or null -> "/dashboard" (fallback)
 */
export function sanitizeReturnTo(path: string | null | undefined): string {
  if (!path) return '/dashboard'
  const trimmed = path.trim()

  // Must begin with a single forward slash and cannot have backslashes
  if (!trimmed.startsWith('/') || trimmed.startsWith('//') || trimmed.includes('\\')) {
    return '/dashboard'
  }

  // Reject dangerous schemes or protocol patterns
  if (
    trimmed.includes(':') ||
    trimmed.toLowerCase().includes('javascript') ||
    trimmed.toLowerCase().includes('data:')
  ) {
    return '/dashboard'
  }

  // Validate character set: relative internal paths, optional query string
  // e.g. /planner, /journeys, /household/admin?fixture=1
  const internalPathPattern = /^\/[a-zA-Z0-9_\-/]+(\?[a-zA-Z0-9_\-=&%]*)?$/
  if (!internalPathPattern.test(trimmed)) {
    return '/dashboard'
  }

  return trimmed
}
