import type { OrbState } from 'orb-ui'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { VoiceState } from '../components/voice/state'
import { createVoiceAdapter, VoiceError } from '../services/voice'

export function useVoice(onDeletionProposed: (memoryId: string) => void) {
  const [remembering, setRemembering] = useState(false)
  const [caption, setCaption] = useState('')
  const [{ adapter, tellAgent }] = useState(() =>
    createVoiceAdapter(setRemembering, setCaption, onDeletionProposed),
  )
  const [orbState, setOrbState] = useState<OrbState>('idle')
  const [error, setError] = useState<string | null>(null)
  const inCall = useRef(false)

  const stop = useCallback(() => {
    inCall.current = false
    setRemembering(false)
    setCaption('')
    void adapter.stop()
  }, [adapter])

  const start = useCallback(async () => {
    setError(null)
    setCaption('')
    try {
      await adapter.start()
      inCall.current = true
    } catch (failure) {
      setError(
        failure instanceof VoiceError
          ? failure.message
          : 'The call could not start. Try again.',
      )
    }
  }, [adapter])

  useEffect(() => {
    const unsubscribe = adapter.subscribe((signal) => {
      setOrbState(signal.state)
      const ended = signal.state === 'idle' || signal.state === 'error'
      if (ended && inCall.current) {
        stop()
        setError('The call ended unexpectedly. Try again.')
      }
    })
    return () => {
      unsubscribe()
      stop()
    }
  }, [adapter, stop])

  let state: VoiceState = orbState
  if (error) state = 'error'
  else if (remembering && (orbState === 'thinking' || orbState === 'listening')) {
    state = 'remembering'
  }
  return { adapter, state, caption, error, start, stop, tellAgent }
}

