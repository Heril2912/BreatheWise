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
}

export function VoiceOrb({ variant }: VoiceOrbProps) {
  return (
    <div
      className={`voice-orb-shell voice-orb-shell--${variant}`}
      aria-hidden="true"
    >
      <div className="voice-orb-halo" />
      <div className="voice-orb-core" />
    </div>
  )
}
