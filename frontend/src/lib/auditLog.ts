import { getDashboardKey } from './dashboardAuth'

const STORAGE_KEY = 'ueba-audit-log'

export type AuditForm = 'umbrales' | 'acciones' | 'reentrenamiento'

export type AuditEntry = {
  timestamp: string
  form: AuditForm
  before: unknown
  after: unknown
  actor: string
}

// Hash no-criptográfico (FNV-1a) solo para no guardar la key completa en claro
// junto al log. No es un requisito de seguridad, es para no repetir el secreto
// en un storage pensado para debug/demo.
function shortHash(value: string): string {
  let hash = 0x811c9dc5
  for (let i = 0; i < value.length; i++) {
    hash ^= value.charCodeAt(i)
    hash = Math.imul(hash, 0x01000193)
  }
  return (hash >>> 0).toString(16).padStart(8, '0')
}

function actorId(): string {
  const key = getDashboardKey()
  return key ? shortHash(key) : 'sin-key'
}

/**
 * Registro de auditoría client-side: no hay endpoint de auditoría en la API
 * todavía (ver docs/xai_y_reentrenamiento.md para el patrón equivalente en
 * reentrenamiento). Vive en sessionStorage, no persiste entre navegadores ni
 * dispositivos. Este es el único punto que escribe el registro: el día que
 * exista `POST /config/auditoria`, reemplazar el cuerpo de esta función por la
 * llamada HTTP en vez de tocar los 3 hooks que la invocan.
 */
function persistEntry(entry: AuditEntry): void {
  const current = getAuditLog()
  sessionStorage.setItem(STORAGE_KEY, JSON.stringify([entry, ...current]))
}

export function recordAuditEntry(form: AuditForm, before: unknown, after: unknown): void {
  persistEntry({
    timestamp: new Date().toISOString(),
    form,
    before,
    after,
    actor: actorId(),
  })
}

export function getAuditLog(): AuditEntry[] {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY)
    return raw ? (JSON.parse(raw) as AuditEntry[]) : []
  } catch {
    return []
  }
}
