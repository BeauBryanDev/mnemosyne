import { useEffect, useState } from 'react'
import type { Memory } from '../../services/memories'

type Props = {
  memory: Memory
  deleting: boolean
  error: string | null
  onDelete: () => void
  onKeep: () => void
}

const ARMING_MS = 700

const dayFormat = new Intl.DateTimeFormat('en', { dateStyle: 'long' })

function describeDay({ occurred_at, created_at }: Memory) {
  // Without a time, a plain date would be read as UTC and could show the day before.
  return occurred_at
    ? `Happened on ${dayFormat.format(new Date(`${occurred_at}T00:00`))}`
    : `Saved on ${dayFormat.format(new Date(created_at))}`
}

export default function MemoryCard({ memory, deleting, error, onDelete, onKeep }: Props) {
  // A double click on one card must not reach the Delete button of the next one.
  const [armed, setArmed] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setArmed(true), ARMING_MS)
    return () => clearTimeout(timer)
  }, [])

  return (
    <section
      aria-labelledby="deletion-title"
      className="border-t border-silver/30 bg-basin px-6 py-6 lg:rounded-lg lg:border"
    >
      <h2 id="deletion-title" className="font-display text-xl text-moonlight">
        Delete this memory?
      </h2>
      <p className="mt-4 max-h-48 overflow-y-auto whitespace-pre-wrap break-words text-lg leading-snug text-moonlight">
        {memory.content}
      </p>
      <p className="mt-2">{describeDay(memory)}</p>
      <p className={`mt-4 ${error ? 'text-ember' : ''}`}>{error ?? 'This cannot be undone.'}</p>
      <div className="mt-5 flex gap-3">
        <button
          type="button"
          onClick={onDelete}
          disabled={deleting || !armed}
          className="rounded bg-ember px-4 py-2 font-bold text-depth hover:bg-ember/85 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-moonlight disabled:opacity-60"
        >
          {deleting ? 'Deleting' : 'Delete'}
        </button>
        <button
          type="button"
          onClick={onKeep}
          disabled={deleting}
          className="rounded border border-silver/40 px-4 py-2 text-moonlight hover:border-silver focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-moonlight disabled:opacity-60"
        >
          Keep it
        </button>
      </div>
    </section>
  )
}
