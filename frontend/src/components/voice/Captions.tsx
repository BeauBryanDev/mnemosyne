import { useLayoutEffect, useRef } from 'react'

type Props = { text: string }

// Not a live region: a screen reader would talk over the voice it transcribes.
export default function Captions({ text }: Props) {
  const box = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight
  }, [text])

  return (
    <div
      ref={box}
      role="region"
      aria-label="Captions"
      tabIndex={0}
      className="mt-3 h-28 w-full max-w-xl overflow-y-auto whitespace-pre-line text-center text-lg text-silver"
    >
      {text}
    </div>
  )
}
