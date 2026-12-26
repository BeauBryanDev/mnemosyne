export type Memory = {
  id: string
  content: string
  memory_type: 'thought' | 'idea' | 'experience' | 'fact'
  occurred_at: string | null
  created_at: string
}

const urlOf = (id: string) => `/api/memories/${encodeURIComponent(id)}`

export async function getMemory(id: string): Promise<Memory> {
  const response = await fetch(urlOf(id))
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return response.json()
}

export async function deleteMemory(id: string): Promise<void> {
  const response = await fetch(urlOf(id), { method: 'DELETE' })
  // 404 means it is already gone, which is what the user asked for.
  if (!response.ok && response.status !== 404) throw new Error(`HTTP ${response.status}`)
}
