import { Orb, type OrbThemeName } from 'orb-ui'
import { STATE_LABELS, type VoiceState } from '../voice/state'

type Props = {
  state: VoiceState
  inputVolume?: number
  outputVolume?: number
  theme?: OrbThemeName
  onStart: () => void
  onStop: () => void
}

// The only file that knows about orb-ui, so the visual can be replaced here.
export default function MemoryOrb({
  state,
  inputVolume = 0,
  outputVolume = 0,
  theme = 'cloud',
  onStart,
  onStop,
}: Props) {
  return (
    <div className="flex flex-col items-center gap-6">
      <Orb
        signal={{
          state: state === 'remembering' ? 'thinking' : state,
          inputVolume,
          outputVolume,
        }}
        theme={theme}
        size={280}
        onStart={onStart}
        onStop={onStop}
        aria-label={state === 'idle' ? 'Start talking' : 'Stop talking'}
      />
      <p role="status" className="text-sm tracking-widest text-slate-400">
        {STATE_LABELS[state]}
      </p>
    </div>
  )
}


