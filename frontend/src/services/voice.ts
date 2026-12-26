import { createOpenAIRealtimeAdapter } from 'orb-ui/adapters'

/** An error whose message can be shown to the user as it is. */
export class VoiceError extends Error {}

async function requestMicrophone(constraints: MediaStreamConstraints) {
  if (!navigator.mediaDevices) {
    throw new VoiceError('The microphone only works over HTTPS or on localhost.')
  }
  try {
    return await navigator.mediaDevices.getUserMedia(constraints)
  } catch (error) {
    const name = error instanceof DOMException ? error.name : ''
    if (name === 'NotAllowedError') {
      throw new VoiceError(
        'Mnemosyne needs your microphone to hear you. Allow it in your browser’s site settings, then try again.',
      )
    }
    if (name === 'NotFoundError') {
      throw new VoiceError('No microphone found. Connect one, then try again.')
    }
    if (name === 'NotReadableError') {
      throw new VoiceError('Another app is using your microphone. Close it, then try again.')
    }
    throw new VoiceError('Could not open your microphone. Check it, then try again.')
  }
}

// The backend opens the call with its own API key and joins it to run the memory
// tools, so the browser sends its offer there and never talks to OpenAI for this.
async function openCall(_url: RequestInfo | URL, init?: RequestInit) {
  const response = await fetch('/api/voice/calls', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sdp: init?.body }),
    signal: init?.signal,
  }).catch(() => null)
  const body = await response?.json().catch(() => null)
  if (!body) {
    throw new VoiceError('Cannot reach Mnemosyne. Check that the server is running.')
  }
  if (!response?.ok || typeof body.sdp !== 'string') {
    const detail = typeof body.detail === 'string' ? body.detail : 'Unexpected answer'
    throw new VoiceError(`The call could not start. ${detail}.`)
  }
  return new Response(body.sdp)
}

type ProviderResponse = {
  status?: string
  output?: { type?: string; name?: string; arguments?: string }[]
}

// Same rule as the backend: an interrupted response is not a request.
function proposedDeletions(response: ProviderResponse): string[] {
  if (response.status !== 'completed') return []
  return (response.output ?? [])
    .filter((item) => item.type === 'function_call' && item.name === 'propose_deletion')
    .flatMap((item) => {
      try {
        const id = JSON.parse(item.arguments ?? '').memory_id
        return typeof id === 'string' ? [id] : []
      } catch {
        return []
      }
    })
}

/** orb-ui measures the audio and tracks the states; this adds what it cannot see. */
export function createVoiceAdapter(
  onRemembering: (remembering: boolean) => void,
  onCaption: (caption: string) => void,
  onDeletionProposed: (memoryId: string) => void,
) {
  let events: RTCDataChannel | null = null

  function createPeerConnection() {
    let caption = ''
    let captionItem = ''
    let interruptedResponse = ''
    const peer = new RTCPeerConnection()
    const createDataChannel = peer.createDataChannel.bind(peer)
    peer.createDataChannel = (label, options) => {
      const channel = createDataChannel(label, options)
      events = channel
      channel.addEventListener('message', (message) => {
        const event = JSON.parse(String(message.data))
        if (event.type === 'error') {
          // Provider warnings do not end the call, so they must not look like a failure.
          console.warn('Voice provider error', event.error?.code)
          message.stopImmediatePropagation()
        } else if (event.type === 'response.function_call_arguments.done') {
          onRemembering(true)
        } else if (event.type === 'response.done') {
          proposedDeletions(event.response).forEach(onDeletionProposed)
        } else if (event.type === 'response.output_audio_transcript.delta') {
          if (event.response_id === interruptedResponse) return
          caption = event.item_id === captionItem ? caption + event.delta : event.delta
          captionItem = event.item_id
          onCaption(caption)
        } else if (event.type === 'response.output_audio_transcript.done') {
          if (event.response_id === interruptedResponse) return
          caption = event.transcript
          captionItem = event.item_id
          onCaption(caption)
        } else if (event.type === 'output_audio_buffer.cleared') {
          // The user cut the answer short: text still on its way was never heard.
          interruptedResponse = event.response_id
        } else if (
          event.type === 'output_audio_buffer.started' ||
          event.type === 'input_audio_buffer.speech_started'
        ) {
          onRemembering(false)
        }
      })
      return channel
    }
    return peer
  }

  const adapter = createOpenAIRealtimeAdapter({
    // Required by orb-ui, unused here: the real key never leaves the backend.
    getClientSecret: async () => 'held-by-the-backend',
    getUserMedia: requestMicrophone,
    fetch: openCall,
    createPeerConnection,
  })

  // Adds a note to the conversation without making the agent speak.
  function tellAgent(text: string) {
    if (events?.readyState !== 'open') return
    events.send(
      JSON.stringify({
        type: 'conversation.item.create',
        item: { type: 'message', role: 'system', content: [{ type: 'input_text', text }] },
      }),
    )
  }

  return { adapter, tellAgent }
}

