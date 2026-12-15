const STORAGE_KEY = 'ueba-alert-ack'

function readAcked(): Set<string> {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY)
    return raw ? new Set(JSON.parse(raw) as string[]) : new Set()
  } catch {
    return new Set()
  }
}

export function isAcknowledged(uid: string): boolean {
  return readAcked().has(uid)
}

export function acknowledge(uid: string): void {
  const acked = readAcked()
  acked.add(uid)
  sessionStorage.setItem(STORAGE_KEY, JSON.stringify([...acked]))
}
