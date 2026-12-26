import { useCallback, useState } from 'react'
import { deleteMemory, getMemory, type Memory } from '../services/memories'

/** Memories the agent proposed to delete, waiting one by one for the user's click. */
export function useDeletions() {
  const [queue, setQueue] = useState<Memory[]>([])
  const [deleting, setDeleting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const current = queue.at(0) ?? null

  // The card shows what is stored, not what the agent says is stored.
  const propose = useCallback(async (id: string) => {
    const memory = await getMemory(id).catch(() => null)
    if (!memory) return
    setQueue((waiting) =>
      waiting.some((other) => other.id === memory.id) ? waiting : [...waiting, memory],
    )
  }, [])

  const dismiss = () => {
    setError(null)
    setQueue((waiting) => waiting.slice(1))
  }

  const confirm = async () => {
    if (!current || deleting) return false
    setDeleting(true)
    setError(null)
    try {
      await deleteMemory(current.id)
      dismiss()
      return true
    } catch {
      setError('Not deleted. Check that the server is running, then try again.')
      return false
    } finally {
      setDeleting(false)
    }
  }

  return { current, deleting, error, propose, dismiss, confirm }
}
