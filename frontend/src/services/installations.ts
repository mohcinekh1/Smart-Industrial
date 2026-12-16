import { notifySessionExpired } from './session.ts'
export type Installation = {
  id: string
  domainId: string
  code: string
  name: string
  timeZone: string
}

export type InstallationPage = { items: Installation[], page: number, size: number }
export type ReadFailure = 'unauthenticated' | 'forbidden' | 'invalid_response' | 'server' | 'network'

export class InstallationReadError extends Error {
  readonly kind: ReadFailure
  readonly status: number | undefined
  readonly code: string | undefined

  constructor(kind: ReadFailure, status?: number, code?: string) {
    super(`Lecture des installations impossible : ${kind}`)
    this.name = 'InstallationReadError'
    this.kind = kind
    this.status = status
    this.code = code
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isInstallation(value: unknown): value is Installation {
  return isRecord(value) && typeof value.id === 'string' && typeof value.domainId === 'string'
    && typeof value.code === 'string' && typeof value.name === 'string' && typeof value.timeZone === 'string'
}

function isInstallationPage(value: unknown): value is InstallationPage {
  return isRecord(value) && Array.isArray(value.items) && value.items.every(isInstallation)
    && Number.isInteger(value.page) && Number.isInteger(value.size)
}

export async function readInstallation(id: string, signal?: AbortSignal): Promise<Installation> {
  const response = await readJson(`/api/v1/installations/${encodeURIComponent(id)}`, signal)
  if (!isInstallation(response)) throw new InstallationReadError('invalid_response', 200)
  return response
}

export async function readJson(path: string, signal?: AbortSignal, fetchImpl: typeof fetch = fetch): Promise<unknown> {
  let response: Response
  try { response = await fetchImpl(path, { method: 'GET', credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json' }, signal }) }
  catch (error) {
    if (signal?.aborted || (error instanceof Error && error.name === 'AbortError')) throw error
    throw new InstallationReadError('network')
  }
  if (response.status === 401) { notifySessionExpired(); throw new InstallationReadError('unauthenticated', 401) }
  if (response.status === 403) throw new InstallationReadError('forbidden', 403)
  if (!response.ok) throw new InstallationReadError('server', response.status)
  try { return await response.json() } catch (error) {
    if (signal?.aborted || (error instanceof Error && error.name === 'AbortError')) throw error
    throw new InstallationReadError('invalid_response', response.status)
  }
}

/** La même origine est requise pour la session ; aucun secret n'est conservé ici. */
export async function readInstallations(
  options: { page?: number, size?: number, signal?: AbortSignal, fetchImpl?: typeof fetch } = {},
): Promise<InstallationPage> {
  const { page = 0, size = 50, signal, fetchImpl = fetch } = options
  if (!Number.isInteger(page) || page < 0 || page > 10000 || !Number.isInteger(size) || size < 1 || size > 100) {
    throw new RangeError('Pagination invalide')
  }

  const query = new URLSearchParams({ page: String(page), size: String(size) })
  const payload = await readJson(`/api/v1/installations?${query}`, signal, fetchImpl)
  if (!isInstallationPage(payload)) throw new InstallationReadError('invalid_response', 200)
  return payload
}
