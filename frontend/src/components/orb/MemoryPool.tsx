import type { OrbAdapter } from 'orb-ui'
import { useEffect, useRef } from 'react'

const RING_LIFE_MS = 4200
const LOUD_INTERVAL_MS = 260
const QUIET_INTERVAL_MS = 1700

type Ring = { born: number; strength: number }

/** Silver ripples on the surface below the Orb: each voice sets them moving. */
export default function MemoryPool({ adapter }: { adapter: OrbAdapter }) {
  const canvasRef = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const canvas = canvasRef.current
    const context = canvas?.getContext('2d')
    if (!canvas || !context) return

    let level = 0
    const unsubscribe = adapter.subscribe((signal) => {
      if (signal.state === 'speaking') level = signal.outputVolume ?? 0
      else if (signal.state === 'listening') level = signal.inputVolume ?? 0
      else level = 0
    })

    const resize = () => {
      const ratio = Math.min(window.devicePixelRatio, 2)
      canvas.width = canvas.clientWidth * ratio
      canvas.height = canvas.clientHeight * ratio
      context.setTransform(ratio, 0, 0, ratio, 0, 0)
    }
    const observer = new ResizeObserver(resize)
    observer.observe(canvas)
    resize()

    const drawRing = (progress: number, strength: number) => {
      const width = canvas.clientWidth
      const height = canvas.clientHeight
      const radius = (0.12 + progress * 0.36) * Math.min(width, 1100)
      context.globalAlpha = (1 - progress) ** 1.6 * (0.16 + strength * 0.7)
      context.lineWidth = 0.8 + strength * 2.4 * (1 - progress)
      context.beginPath()
      context.ellipse(width / 2, height / 2, radius, radius * 0.24, 0, 0, Math.PI * 2)
      context.stroke()
    }

    const stillWater = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    let rings: Ring[] = []
    let lastRing = -Infinity
    let frame = 0
    const draw = (now: number) => {
      context.clearRect(0, 0, canvas.clientWidth, canvas.clientHeight)
      context.strokeStyle = '#d0d0d4'
      if (stillWater) {
        for (const progress of [0.1, 0.35, 0.6]) drawRing(progress, level * 0.5)
      } else {
        const interval = QUIET_INTERVAL_MS + (LOUD_INTERVAL_MS - QUIET_INTERVAL_MS) * level
        if (now - lastRing > interval) {
          rings.push({ born: now, strength: level })
          lastRing = now
        }
        rings = rings.filter((ring) => now - ring.born < RING_LIFE_MS)
        for (const ring of rings) drawRing((now - ring.born) / RING_LIFE_MS, ring.strength)
      }
      frame = requestAnimationFrame(draw)
    }
    frame = requestAnimationFrame(draw)

    return () => {
      cancelAnimationFrame(frame)
      observer.disconnect()
      unsubscribe()
    }
  }, [adapter])

  return <canvas ref={canvasRef} className="pool" aria-hidden="true" />
}
