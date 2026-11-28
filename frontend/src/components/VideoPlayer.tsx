import { useState, useRef, useEffect } from 'react'

interface VideoPlayerProps {
  src: string
  poster: string
  alt: string
  className?: string
  aspectRatio?: string
  borderRadius?: string
  showControls?: boolean
  paused?: boolean
}

/**
 * Accessible Video Player
 * - Muted, looping, autoplaying, playsInline
 * - Optional visible pause/play toggle button when showControls is true
 * - Reduced motion support (prefers-reduced-motion shows poster image only)
 */
export function VideoPlayer({
  src,
  poster,
  alt,
  className = '',
  aspectRatio = '16/9',
  borderRadius = '12px',
  showControls = false,
  paused = false,
}: VideoPlayerProps) {
  const [isPlaying, setIsPlaying] = useState(true)
  const [prefersReducedMotion, setPrefersReducedMotion] = useState(() => {
    if (typeof window === 'undefined') return false
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches
  })
  const videoRef = useRef<HTMLVideoElement>(null)

  useEffect(() => {
    const mediaQuery = window.matchMedia('(prefers-reduced-motion: reduce)')
    const handler = (e: MediaQueryListEvent) => setPrefersReducedMotion(e.matches)
    mediaQuery.addEventListener('change', handler)
    return () => mediaQuery.removeEventListener('change', handler)
  }, [])

  const togglePlay = () => {
    if (!videoRef.current) return
    if (isPlaying) {
      videoRef.current.pause()
      setIsPlaying(false)
    } else {
      videoRef.current.play().catch(() => {})
      setIsPlaying(true)
    }
  }

  return (
    <div
      className={`bw-video-container ${className}`}
      style={{
        position: 'relative',
        width: '100%',
        aspectRatio,
        borderRadius,
        overflow: 'hidden',
        backgroundColor: '#1C1D20',
        boxShadow: 'var(--bw-shadow-card)',
      }}
    >
      {prefersReducedMotion || paused ? (
        <img
          src={poster}
          alt={alt}
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
          }}
        />
      ) : (
        <>
          <video
            ref={videoRef}
            src={src}
            poster={poster}
            muted
            loop
            autoPlay
            playsInline
            aria-label={alt}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              display: 'block',
            }}
          />

          {/* Accessible Visible Pause / Play Button only when showControls is true */}
          {showControls && (
            <button
              type="button"
              onClick={togglePlay}
              aria-label={isPlaying ? 'Pause video' : 'Play video'}
              style={{
                position: 'absolute',
                bottom: '12px',
                right: '12px',
                padding: '6px 12px',
                backgroundColor: 'rgba(28, 29, 32, 0.75)',
                color: '#FFFFFF',
                border: '1px solid rgba(255, 255, 255, 0.2)',
                borderRadius: 'var(--bw-radius-pill, 9999px)',
                fontSize: '0.75rem',
                fontFamily: 'var(--bw-font-sans)',
                fontWeight: 500,
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                gap: '6px',
                backdropFilter: 'blur(6px)',
                WebkitBackdropFilter: 'blur(6px)',
                zIndex: 3,
              }}
            >
              {isPlaying ? (
                <>
                  <svg width="12" height="12" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
                    <path d="M4 3h3v10H4V3zm5 0h3v10H9V3z" />
                  </svg>
                  <span>Pause</span>
                </>
              ) : (
                <>
                  <svg width="12" height="12" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
                    <path d="M4 3.5v9l8-4.5-8-4.5z" />
                  </svg>
                  <span>Play</span>
                </>
              )}
            </button>
          )}
        </>
      )}
    </div>
  )
}
