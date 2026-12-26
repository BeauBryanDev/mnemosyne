import { useState } from 'react'
import MemoryOrb from './components/orb/MemoryOrb'
import { STATE_LABELS, type VoiceState } from './components/voice/state'

const THEMES = ['cloud', 'radial', 'circle', 'bars'] as const
const STATES = Object.keys(STATE_LABELS) as VoiceState[]

// Temporary preview: the controls go away once the voice drives the state.
export default function App() {
  const [state, setState] = useState<VoiceState>('idle')
  const [theme, setTheme] = useState<(typeof THEMES)[number]>('cloud')
  const [volume, setVolume] = useState(0.5)

  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-10">
      <h1 className="text-3xl font-light tracking-widest">Mnemosyne</h1>
      <MemoryOrb
        state={state}
        theme={theme}
        inputVolume={volume}
        outputVolume={volume}
        onStart={() => setState('listening')}
        onStop={() => setState('idle')}
      />
      <div className="flex flex-wrap justify-center gap-4 text-sm">
        <label>
          Theme{' '}
          <select
            className="rounded bg-slate-800 p-2"
            value={theme}
            onChange={(event) => setTheme(event.target.value as typeof theme)}
          >
            {THEMES.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
        <label>
          State{' '}
          <select
            className="rounded bg-slate-800 p-2"
            value={state}
            onChange={(event) => setState(event.target.value as VoiceState)}
          >
            {STATES.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2">
          Volume
          <input
            type="range"
            min="0"
            max="1"
            step="0.05"
            value={volume}
            onChange={(event) => setVolume(Number(event.target.value))}
          />
        </label>
      </div>
    </main>
  )
}
