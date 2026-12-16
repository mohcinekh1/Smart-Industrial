export type SessionFailure = 'unauthenticated' | 'forbidden' | 'rate_limited' | 'network' | 'server' | 'invalid_response'
export const SESSION_EXPIRED = 'siip:session-expired'
export function notifySessionExpired() { if (typeof window !== 'undefined') window.dispatchEvent(new Event(SESSION_EXPIRED)) }

export class SessionError extends Error {
  readonly kind: SessionFailure
  constructor(kind: SessionFailure) { super(`Session indisponible : ${kind}`); this.name = 'SessionError'; this.kind = kind }
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  let response: Response
  try { response = await fetch(path, { ...init, credentials: 'same-origin', cache: 'no-store' }) }
  catch (error) {
    if (error instanceof Error && error.name === 'AbortError') throw error
    throw new SessionError('network')
  }
  if (response.status === 401) { notifySessionExpired(); throw new SessionError('unauthenticated') }
  if (response.status === 403) throw new SessionError('forbidden')
  if (response.status === 429) throw new SessionError('rate_limited')
  if (!response.ok) throw new SessionError('server')
  return response
}

export async function csrf(signal?: AbortSignal): Promise<{ headerName: string, token: string }> {
  const response = await request('/api/security/csrf', { signal })
  let body: unknown
  try { body = await response.json() } catch { throw new SessionError('invalid_response') }
  if (typeof body !== 'object' || body === null || !('headerName' in body) || !('token' in body)
    || typeof body.headerName !== 'string' || typeof body.token !== 'string' || !body.headerName || !body.token) {
    throw new SessionError('invalid_response')
  }
  return { headerName: body.headerName, token: body.token }
}

export async function currentSession(signal?: AbortSignal): Promise<{ userId: string }> {
  const response = await request('/api/security/me', { signal })
  let body: unknown
  try { body = await response.json() } catch { throw new SessionError('invalid_response') }
  if (typeof body !== 'object' || body === null || !('userId' in body) || typeof body.userId !== 'string') {
    throw new SessionError('invalid_response')
  }
  return { userId: body.userId }
}

export async function login(username: string, password: string): Promise<void> {
  const token = await csrf()
  await request('/api/security/login', { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded', [token.headerName]: token.token },
    body: new URLSearchParams({ username, password }) })
}

export async function logout(): Promise<void> {
  const token = await csrf()
  await request('/api/security/logout', { method: 'POST', headers: { [token.headerName]: token.token } })
}
