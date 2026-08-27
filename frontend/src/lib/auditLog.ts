import { getDashboardKey } from './dashboardAuth'
import { postAuditoria } from '../api/auditoria'

export type AuditForm = 'umbrales' | 'acciones' | 'reentrenamiento' | 'notificaciones' | 'aprendizaje'

// Hash no-criptográfico (FNV-1a) solo para no guardar la key completa en claro
// junto al log. No es un requisito de seguridad, es para no repetir el secreto
// en un registro pensado para debug/demo.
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
 * Registro de auditoría (RF-17): persiste vía POST /config/auditoria. Se
 * llama en el onSuccess de los hooks de config (umbrales/acciones/
 * reentrenamiento/aprendizaje) ya con before/after disponibles por React
 * Query. Best-effort: si la API no responde, no bloquea ni revierte el
 * cambio de config que ya se aplicó con éxito.
 */
export function recordAuditEntry(form: AuditForm, before: unknown, after: unknown): void {
  postAuditoria({
    form,
    before: before as Record<string, unknown> | null | undefined,
    after: after as Record<string, unknown>,
    actor: actorId(),
  }).catch((err) => {
    console.error('No se pudo persistir la entrada de auditoria', err)
  })
}
