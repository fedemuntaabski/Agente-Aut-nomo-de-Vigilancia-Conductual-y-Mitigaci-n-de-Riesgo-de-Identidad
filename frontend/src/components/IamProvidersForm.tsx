import { useEffect, useState } from 'react'
import { ArrowDown, ArrowUp, Plus, Trash2 } from 'lucide-react'
import type { IAMConfig, IAMProbarOut, IAMProveedor } from '../types'
import FormStatusMessage from './FormStatusMessage'

const MAX_PROVEEDORES = 5
const INPUT =
  'w-full rounded-md border border-border bg-surface px-2 py-1.5 font-mono text-xs text-text transition-colors hover:border-border-strong disabled:cursor-not-allowed disabled:bg-surface-hover disabled:text-text-muted'
const ICON_BTN =
  'rounded-md border border-border p-1.5 text-text-muted hover:bg-surface-hover disabled:cursor-not-allowed disabled:opacity-40'
const TEXT_BTN =
  'rounded-md border border-border px-3 py-2 text-sm text-text hover:bg-surface-hover disabled:cursor-not-allowed disabled:opacity-50'

type IamProvidersFormProps = {
  initial: IAMConfig
  onSave: (proveedores: IAMProveedor[]) => Promise<void>
  onProbar: () => Promise<IAMProbarOut['resultados']>
  readOnly?: boolean
}

function IamProvidersForm({ initial, onSave, onProbar, readOnly }: IamProvidersFormProps) {
  const [items, setItems] = useState<IAMProveedor[]>(initial.proveedores)
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<'idle' | 'saving' | 'success' | 'error'>('idle')
  const [probando, setProbando] = useState(false)
  const [resultados, setResultados] = useState<IAMProbarOut['resultados'] | null>(null)

  // Proveedores activos por entorno (p. ej. el Keycloak de la EC2): se prueba la
  // conexión al abrir para mostrar el estado sin que el admin cargue nada.
  const desdeEntorno = initial.origen === 'entorno' && initial.proveedores.length > 0
  useEffect(() => {
    if (!desdeEntorno || readOnly) return
    onProbar().then(setResultados).catch(() => setResultados(null))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [desdeEntorno, readOnly])

  function cambiar(i: number, parche: Partial<IAMProveedor>) {
    setStatus('idle')
    setItems((prev) => prev.map((it, j) => (j === i ? { ...it, ...parche } : it)))
  }

  function mover(i: number, delta: number) {
    setStatus('idle')
    setItems((prev) => {
      const j = i + delta
      if (j < 0 || j >= prev.length) return prev
      const next = [...prev]
      const tmp = next[i]
      next[i] = next[j]
      next[j] = tmp
      return next
    })
  }

  function agregar() {
    setStatus('idle')
    setItems((prev) => [
      ...prev,
      { nombre: '', tipo: 'keycloak', base_url: '', realm: '', client_id: '', secret_env: 'KEYCLOAK_', tenant: '' },
    ])
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setStatus('saving')
    try {
      await onSave(items)
      setStatus('success')
    } catch (err) {
      setError((err as Error).message)
      setStatus('error')
    }
  }

  async function handleProbar() {
    setError(null)
    setProbando(true)
    try {
      setResultados(await onProbar())
    } catch (err) {
      setResultados(null)
      setError((err as Error).message)
    } finally {
      setProbando(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <p className="text-xs text-text-muted">
        {initial.origen === 'redis'
          ? 'Configuración guardada desde el dashboard.'
          : desdeEntorno
            ? `Proveedor desplegado en el servidor (IAM_PROVIDER=${initial.iam_provider_env}). Guardar acá lo reemplaza por la configuración del dashboard.`
            : `Sin proveedores guardados: rige la variable de entorno IAM_PROVIDER (${initial.iam_provider_env}).`}{' '}
        El primero que conoce al usuario gana. El secreto no se guarda acá: se indica el nombre de la
        variable de entorno que lo contiene, cargada en el servidor.
      </p>

      <ol className="space-y-3">
        {items.map((it, i) => (
          <li key={i} className="space-y-2 rounded-md border border-border p-3">
            <div className="flex items-center gap-2">
              <span className="text-xs font-medium text-text-muted">{i + 1}.</span>
              <input
                aria-label="Nombre"
                placeholder="nombre (ej. socio)"
                value={it.nombre}
                disabled={readOnly}
                onChange={(e) => cambiar(i, { nombre: e.target.value })}
                className={INPUT}
              />
              <select
                aria-label="Tipo"
                value={it.tipo}
                disabled={readOnly}
                onChange={(e) => cambiar(i, { tipo: e.target.value as IAMProveedor['tipo'] })}
                className={INPUT}
              >
                <option value="keycloak">Keycloak</option>
                <option value="entra">Microsoft Entra ID</option>
                <option value="mock">Mock (demo)</option>
              </select>
              <button type="button" aria-label="Subir" disabled={readOnly || i === 0} onClick={() => mover(i, -1)} className={ICON_BTN}>
                <ArrowUp className="h-3.5 w-3.5" />
              </button>
              <button type="button" aria-label="Bajar" disabled={readOnly || i === items.length - 1} onClick={() => mover(i, 1)} className={ICON_BTN}>
                <ArrowDown className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                aria-label="Quitar"
                disabled={readOnly}
                onClick={() => {
                  setStatus('idle')
                  setItems(items.filter((_, j) => j !== i))
                }}
                className={ICON_BTN}
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
            {it.tipo !== 'mock' && (
              <div className="grid gap-2 sm:grid-cols-2">
                {it.tipo === 'keycloak' ? (
                  <>
                    <input aria-label="URL base" placeholder="https://host/auth" value={it.base_url} disabled={readOnly} onChange={(e) => cambiar(i, { base_url: e.target.value })} className={INPUT} />
                    <input aria-label="Realm" placeholder="realm" value={it.realm} disabled={readOnly} onChange={(e) => cambiar(i, { realm: e.target.value })} className={INPUT} />
                  </>
                ) : (
                  <input aria-label="Tenant" placeholder="tenant (id o dominio.onmicrosoft.com)" value={it.tenant} disabled={readOnly} onChange={(e) => cambiar(i, { tenant: e.target.value })} className={`${INPUT} sm:col-span-2`} />
                )}
                <input aria-label="Client ID" placeholder="client_id" value={it.client_id} disabled={readOnly} onChange={(e) => cambiar(i, { client_id: e.target.value })} className={INPUT} />
                <div>
                  <input aria-label="Variable del secreto" placeholder={it.tipo === 'entra' ? 'ENTRA_ACME_CLIENT_SECRET' : 'KEYCLOAK_SOCIO_CLIENT_SECRET'} value={it.secret_env} disabled={readOnly} onChange={(e) => cambiar(i, { secret_env: e.target.value })} className={INPUT} />
                  {it.secret_definido !== undefined && (
                    <span className={`mt-1 block text-xs ${it.secret_definido ? 'text-risk-low-text' : 'text-risk-critical-text'}`}>
                      {it.secret_definido ? 'Variable definida en el servidor.' : 'Variable NO definida en el servidor.'}
                    </span>
                  )}
                </div>
              </div>
            )}
          </li>
        ))}
      </ol>
      {items.length === 0 && <p className="text-sm text-text-muted">Ninguno configurado.</p>}

      {resultados && (
        <ul className="space-y-1 text-sm">
          {resultados.map((r) => (
            <li key={r.proveedor} className={r.ok ? 'text-risk-low-text' : 'text-risk-critical-text'}>
              {r.ok ? 'OK' : 'ERROR'} · <span className="font-mono">{r.proveedor}</span> · {r.ms} ms
              {r.error ? ` · ${r.error}` : ''}
            </li>
          ))}
        </ul>
      )}

      <FormStatusMessage
        status={status}
        successText="Proveedores guardados. Aplican desde el próximo evento."
        errors={error ? [error] : []}
      />

      <div className="flex flex-wrap items-center gap-2">
        <button type="button" disabled={readOnly || items.length >= MAX_PROVEEDORES} onClick={agregar} className={`inline-flex items-center gap-1 ${TEXT_BTN}`}>
          <Plus className="h-4 w-4" /> Agregar proveedor
        </button>
        <button
          type="submit"
          disabled={status === 'saving' || readOnly}
          className="rounded-md bg-brand px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-50"
        >
          {status === 'saving' ? 'Guardando...' : 'Guardar proveedores'}
        </button>
        <button type="button" disabled={readOnly || probando} onClick={handleProbar} className={TEXT_BTN}>
          {probando ? 'Probando...' : 'Probar conexión'}
        </button>
      </div>
    </form>
  )
}

export default IamProvidersForm
