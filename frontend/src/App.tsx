import { useEffect, useState } from 'react'

export default function App() {
  const [status, setStatus] = useState('Connecting')

  useEffect(() => {
    fetch('/api/health')
      .then((response) => setStatus(response.ok ? 'API connected' : 'API error'))
      .catch(() => setStatus('API error'))
  }, [])

  return (
    <main className="grid min-h-screen place-content-center gap-4 text-center">
      <h1 className="text-4xl font-light tracking-widest">Mnemosyne</h1>
      <p role="status">{status}</p>
    </main>
  )
}
