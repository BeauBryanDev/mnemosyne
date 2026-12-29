import MemoryCard from './components/memory/MemoryCard'
import MemoryOrb from './components/orb/MemoryOrb'
import MemoryPool from './components/orb/MemoryPool'
import Captions from './components/voice/Captions'
import { STATE_LABELS } from './components/voice/state'
import { useDeletions } from './hooks/useDeletions'
import { useVoice } from './hooks/useVoice'

export default function App() {
  const deletions = useDeletions()
  const { adapter, state, caption, error, start, stop, tellAgent } = useVoice(deletions.propose)
  const active = state !== 'idle' && state !== 'error'

  const confirmDeletion = async () => {
    const id = deletions.current?.id
    if (await deletions.confirm()) tellAgent(`The user deleted memory ${id}.`)
  }

  const keepMemory = () => {
    tellAgent(`The user chose to keep memory ${deletions.current?.id}.`)
    deletions.dismiss()
  }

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

      <div
        aria-live="polite"
        className="fixed inset-x-0 bottom-0 z-10 lg:inset-x-auto lg:bottom-auto lg:right-10 lg:top-1/2 lg:w-80 lg:-translate-y-1/2"
      >
        {deletions.current && (
          <MemoryCard
            key={deletions.current.id}
            memory={deletions.current}
            deleting={deletions.deleting}
            error={deletions.error}
            onDelete={confirmDeletion}
            onKeep={keepMemory}
          />
        )}
      </div>

      <footer className="max-w-xl self-center text-center text-silver/80">
        Your memories are stored on this computer. While you talk, your voice and what it finds in
        your memories and notes go to OpenAI.
      </footer>
    </div>
  )
}

