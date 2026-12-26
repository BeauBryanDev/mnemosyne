import MemoryOrb from './components/orb/MemoryOrb'
import MemoryPool from './components/orb/MemoryPool'
import Captions from './components/voice/Captions'
import { STATE_LABELS } from './components/voice/state'
import { useVoice } from './hooks/useVoice'

export default function App() {
  const { adapter, state, caption, error, start, stop } = useVoice()
  const active = state !== 'idle' && state !== 'error'

  return (
    <div className="flex min-h-dvh flex-col px-6 py-6 sm:px-10">
      <header className="font-display text-xl text-silver">Mnemosyne</header>

      <main className="flex flex-1 flex-col items-center justify-center">
        <div className="relative">
          <MemoryPool adapter={adapter} />
          <MemoryOrb adapter={adapter} active={active} onStart={start} onStop={stop} />
        </div>
        <p role="status" className="mt-12 font-display text-3xl text-moonlight">
          {STATE_LABELS[state]}
        </p>
        {caption && !error ? (
          <Captions text={caption} />
        ) : (
          <p
            role={error ? 'alert' : undefined}
            className={`mt-3 h-28 max-w-md text-center text-lg ${error ? 'text-ember' : 'text-silver'}`}
          >
            {error ?? (active ? 'Touch it again to end.' : 'Ask about a day, a place or a person.')}
          </p>
        )}
      </main>

      <footer className="max-w-xl self-center text-center text-silver/80">
        Your memories are stored on this computer. While you talk, your voice and the memories it
        finds go to OpenAI.
      </footer>
    </div>
  )
}

