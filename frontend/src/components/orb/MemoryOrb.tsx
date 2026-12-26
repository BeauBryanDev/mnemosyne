import { defineOrbTheme, Orb, type OrbAdapter } from 'orb-ui'
import { useMemo } from 'react'

const SILVER_MIST = defineOrbTheme({
  name: 'cloud',
  preset: 'expressive',
  appearance: {
    deepColor: '#3a3a3e',
    upperColor: '#8a8a90',
    lowerColor: '#c4c4c8',
    highlightColor: '#f5f5f6',
    launchColor: '#a6a6ab',
    spinnerColor: '#e2e2e5',
  },
  geometry: { diameterRatio: 0.72, idleDotScale: 0.8 },
})

const RESTING_SURFACE =
  'radial-gradient(circle at 36% 28%, #f5f5f6 0%, #c4c4c8 26%, #8a8a90 55%, #3a3a3e 100%)'

type Props = {
  adapter: OrbAdapter
  active: boolean
  onStart: () => void
  onStop: () => void
}

// The only component that knows about orb-ui, so the visual can be replaced here.
export default function MemoryOrb({ adapter, active, onStart, onStop }: Props) {
  // The cloud disappears on errors; at rest it stays visible and can be touched again.
  const visible = useMemo<OrbAdapter>(
    () => ({
      subscribe: (listener) =>
        adapter.subscribe((signal) =>
          listener(signal.state === 'error' ? { state: 'idle' } : signal),
        ),
    }),
    [adapter],
  )

  return (
    <div className={active ? undefined : 'orb-resting'}>
      <Orb
        adapter={visible}
        theme={SILVER_MIST}
        size={340}
        className="orb"
        slotProps={{ launch: { style: { background: RESTING_SURFACE } } }}
        onStart={onStart}
        onStop={onStop}
        aria-label={active ? 'End the conversation' : 'Start talking'}
      />
    </div>
  )
}
