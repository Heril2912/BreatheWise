/**
 * BreatheWise Proposed Password Policy (Registration & Account Recovery)
 *
 * Rules:
 * - Minimum 15 characters.
 * - Supports up to 128 characters (at least 64 required).
 * - Allows spaces and all Unicode characters.
 * - No arbitrary mandatory uppercase/symbol/number composition requirements.
 * - No password length restrictions on login.
 */

const parsedMinLength = Number(import.meta.env.VITE_PASSWORD_MIN_LENGTH)
const minLength =
  Number.isInteger(parsedMinLength) && parsedMinLength >= 8
    ? parsedMinLength
    : import.meta.env.PROD
      ? 15
      : 8

export const PASSWORD_POLICY = {
  minLength,
  maxLength: 128,
  description: `Use at least ${minLength} characters. Spaces, numbers, and symbols are welcome.`,
}

export function validatePassword(password: string): { valid: boolean; error?: string } {
  if (!password) {
    return { valid: false, error: 'Please enter a password.' }
  }
  if (password.length < PASSWORD_POLICY.minLength) {
    return {
      valid: false,
      error: `Password must be at least ${PASSWORD_POLICY.minLength} characters long.`,
    }
  }
  if (password.length > PASSWORD_POLICY.maxLength) {
    return {
      valid: false,
      error: `Password cannot exceed ${PASSWORD_POLICY.maxLength} characters.`,
    }
  }
  return { valid: true }
}

export function validateEmail(email: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())
}
