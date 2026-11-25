import { useEffect, useRef, useState } from 'react'
import './VoiceOrb.css'

export type VoiceOrbVariant =
  | 'idle'
  | 'listening'
  | 'capturing'
  | 'processing'
  | 'speaking'
  | 'paused'
  | 'error'
  | 'ended'

interface VoiceOrbProps {
  variant: VoiceOrbVariant
  level?: number
  pitch?: number
}

export function clampOrbScale(level: number, reducedMotion: boolean): number {
  const clamped = Math.max(0, Math.min(1, Number.isFinite(level) ? level : 0))
  const maxExcursion = reducedMotion ? 0.1 : 0.42
  return Number((1 + clamped * maxExcursion).toFixed(3))
}

export function VoiceOrb({ variant, level = 0, pitch = 0 }: VoiceOrbProps) {
  const [smoothedLevel, setSmoothedLevel] = useState(0)
  const smoothedRef = useRef(0)

  const isMicActive = variant === 'listening' || variant === 'capturing'

  useEffect(() => {
    if (!isMicActive) {
      smoothedRef.current = 0
      setSmoothedLevel(0)
      return
    }
    const prev = smoothedRef.current
    // Fast attack (0.55), slower release (0.2) to avoid jitter
    const alpha = level > prev ? 0.55 : 0.2
    const next = prev + (level - prev) * alpha
    const settled = next < 0.01 ? 0 : next
    smoothedRef.current = settled
    setSmoothedLevel(settled)
  }, [level, isMicActive])

  const reducedMotion =
    typeof window !== 'undefined' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches

  const clampedPitch = Math.max(0, Math.min(1, Number.isFinite(pitch) ? pitch : 0))
  const coreScale = isMicActive ? clampOrbScale(smoothedLevel, reducedMotion) : 1
  const haloScale = isMicActive
    ? Number(
        (
          0.92 +
          smoothedLevel * (reducedMotion ? 0.08 : 0.38) +
          clampedPitch * (reducedMotion ? 0.04 : 0.18)
        ).toFixed(3)
      )
    : undefined

  return (
    <div
      className={`voice-orb-shell voice-orb-shell--${variant}`}
      aria-hidden="true"
    >
      <div
        className="voice-orb-halo"
        style={haloScale !== undefined ? { transform: `scale(${haloScale})` } : undefined}
      />
      <div
        className="voice-orb-core"
        style={isMicActive ? { transform: `scale(${coreScale})` } : undefined}
      />
    </div>
  )
}
