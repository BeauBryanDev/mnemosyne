export type VoiceState =
  | 'idle'
  | 'connecting'
  | 'listening'
  | 'thinking'
  | 'remembering'
  | 'speaking'
  | 'error'

export const STATE_LABELS: Record<VoiceState, string> = {
  idle: 'Tap to talk',
  connecting: 'Connecting',
  listening: 'Listening',
  thinking: 'Thinking',
  remembering: 'Remembering',
  speaking: 'Speaking',
  error: 'Something went wrong',
}

