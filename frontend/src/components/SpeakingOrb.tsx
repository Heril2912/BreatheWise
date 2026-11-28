import { useEffect, useRef, useImperativeHandle, forwardRef, type CSSProperties } from 'react'
import '../vendor/speaking-orb/speaking-orb.js'

export type SpeakingOrbState = 'listening' | 'thinking' | 'searching' | 'speaking' | 'done'

export interface SpeakingOrbHandle {
  say: (text: string, options?: { words?: Array<{ w: string; start: number; end: number }>; audio?: HTMLAudioElement; voice?: SpeechSynthesisVoice }) => void
  stop: () => void
  getElement: () => HTMLElement | null
}

export interface SpeakingOrbProps {
  state?: SpeakingOrbState
  level?: number // 0.0 to 1.0
  particles?: number // Defaults to component default if omitted
  onEnd?: () => void
  className?: string
  style?: CSSProperties
  onClick?: () => void
}

// Add TypeScript JSX typing for custom element <speaking-orb>
declare module 'react' {
  namespace JSX {
    interface IntrinsicElements {
      'speaking-orb': React.DetailedHTMLProps<
        React.HTMLAttributes<HTMLElement> & {
          state?: string
          level?: string | number
          particles?: string | number
          rest?: string
        },
        HTMLElement
      >
    }
  }
}

interface CustomSpeakingOrbElement extends HTMLElement {
  say: (text: string, options?: { words?: Array<{ w: string; start: number; end: number }>; audio?: HTMLAudioElement; voice?: SpeechSynthesisVoice }) => void
  state: string
  level: number
  particles: number
}

export const SpeakingOrb = forwardRef<SpeakingOrbHandle, SpeakingOrbProps>(function SpeakingOrb(
  {
    state = 'listening',
    level = 0,
    particles,
    onEnd,
    className,
    style,
    onClick,
  },
  ref
) {
  const orbRef = useRef<CustomSpeakingOrbElement | null>(null)

  // Expose say and stop imperatively
  useImperativeHandle(
    ref,
    () => ({
      say: (text: string, options?: { words?: Array<{ w: string; start: number; end: number }>; audio?: HTMLAudioElement; voice?: SpeechSynthesisVoice }) => {
        if (orbRef.current && typeof orbRef.current.say === 'function') {
          orbRef.current.say(text, options)
        }
      },
      stop: () => {
        if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
          window.speechSynthesis.cancel()
        }
        if (orbRef.current) {
          orbRef.current.state = 'listening'
        }
      },
      getElement: () => orbRef.current,
    }),
    []
  )

  // Listen for the custom 'end' event dispatched by speaking-orb when done speaking
  useEffect(() => {
    const el = orbRef.current
    if (!el || !onEnd) return

    const handleSpeechEnd = () => {
      onEnd()
    }

    el.addEventListener('end', handleSpeechEnd)
    return () => {
      el.removeEventListener('end', handleSpeechEnd)
    }
  }, [onEnd])

  // Stop any active speech synthesis on unmount
  useEffect(() => {
    return () => {
      if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel()
      }
    }
  }, [])

  // Update attributes directly on the custom element instance to avoid React's custom-element
  // property-setting logic on getter-only properties (such as `level` and `particles`)
  useEffect(() => {
    const el = orbRef.current
    if (!el) return
    el.setAttribute('state', state)
  }, [state])

  useEffect(() => {
    const el = orbRef.current
    if (!el) return
    el.setAttribute('level', level.toFixed(3))
  }, [level])

  useEffect(() => {
    const el = orbRef.current
    if (!el) return
    if (particles !== undefined) {
      el.setAttribute('particles', String(particles))
    } else {
      el.removeAttribute('particles')
    }
  }, [particles])

  return (
    <speaking-orb
      ref={orbRef}
      className={className}
      style={{
        display: 'block',
        cursor: onClick ? 'pointer' : 'default',
        ...style,
      }}
      onClick={onClick}
    />
  )
})
