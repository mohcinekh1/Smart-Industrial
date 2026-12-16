import { InstallationReadError, readJson } from './installations.ts'
import { csrf, SessionError } from './session.ts'
import { isRecord } from './analysis-history.ts'

export type AccountStatus = 'ACTIVE' | 'DISABLED'
export type RoleCode = 'PLATFORM_ADMIN' | 'MAINTENANCE_MANAGER' | 'OPERATOR'
export const roleNames: Record<RoleCode, string> = { PLATFORM_ADMIN: 'Administrateur de plateforme', MAINTENANCE_MANAGER: 'Responsable de maintenance', OPERATOR: 'Opérateur / technicien' }
export type AdminContext = { userId: string, displayName: string, administrator: boolean, bootstrapAvailable: boolean }
export type Account = { id: string, email: string, displayName: string, status: AccountStatus, version: number, createdAt: string, updatedAt: string, hasCredential: boolean, credentialUpdatedAt: string | null, platformAdmin: boolean, localAccessCount: number }
export type Grant = { roleCode: RoleCode, roleName: string, scope: 'PLATFORM' | 'INSTALLATION', installationId: string | null, installationName: string | null, grantedAt: string, revokedAt: string | null, active: boolean, installationActive: boolean | null }
export type AccountEvent = { id: string, action: string, actorId: string, actorName: string, occurredAt: string, comment: string, changes: Record<string, unknown> }
export type AccountDetail = { account: Account, grants: Grant[], moreGrants: boolean, history: { items: AccountEvent[], hasMore: boolean }, self: boolean }
export type AccountPage<T> = { items: T[], page: number, size: number, total: number }
export type AdminInstallation = { id: string, name: string, code: string, active: boolean }
export type NewAccount = { email: string, displayName: string, password: string, initialRole: RoleCode | 'NONE', installationId: string | null, comment: string }
const uuid = (v: unknown) => typeof v === 'string' && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(v)
const instant = (v: unknown) => typeof v === 'string' && /(?:Z|[+-]\d\d:\d\d)$/.test(v) && Number.isFinite(Date.parse(v))
const integer = (v: unknown) => Number.isSafeInteger(v) && (v as number) >= 0
const bad = () => new InstallationReadError('invalid_response', 200)
function noSecrets(v: unknown): boolean {
  if (Array.isArray(v)) return v.every(noSecrets)
  if (isRecord(v)) return Object.entries(v).every(([k, value]) => !/^(password|passwordHash|password_hash|credentialId|apiKey|token)$/i.test(k) && noSecrets(value))
  return true
}
export function parseAccount(v: unknown): Account {
  if (!isRecord(v) || !uuid(v.id) || typeof v.email !== 'string' || typeof v.displayName !== 'string'
    || !['ACTIVE', 'DISABLED'].includes(String(v.status)) || !integer(v.version) || !integer(v.localAccessCount)
    || typeof v.hasCredential !== 'boolean' || typeof v.platformAdmin !== 'boolean' || ![v.createdAt, v.updatedAt].every(instant)
    || !(v.credentialUpdatedAt === null || instant(v.credentialUpdatedAt)) || !noSecrets(v)) throw bad()
  return v as Account
}
export function parseAccountDetail(v: unknown, id: string): AccountDetail {
  if (!isRecord(v) || !Array.isArray(v.grants) || v.grants.length > 1000 || typeof v.moreGrants !== 'boolean' || typeof v.self !== 'boolean'
    || !isRecord(v.history) || !Array.isArray(v.history.items) || v.history.items.length > 100 || typeof v.history.hasMore !== 'boolean' || !noSecrets(v)) throw bad()
  const account = parseAccount(v.account); if (account.id !== id) throw bad()
  for (const g of v.grants) {
    if (!isRecord(g) || !Object.hasOwn(roleNames, String(g.roleCode)) || typeof g.roleName !== 'string' || typeof g.active !== 'boolean'
      || !instant(g.grantedAt) || !(g.revokedAt === null || instant(g.revokedAt))) throw bad()
    if (g.roleCode === 'PLATFORM_ADMIN' ? g.scope !== 'PLATFORM' || g.installationId !== null || g.installationName !== null || g.installationActive !== null
      : g.scope !== 'INSTALLATION' || !uuid(g.installationId) || typeof g.installationName !== 'string' || typeof g.installationActive !== 'boolean') throw bad()
  }
  for (const e of v.history.items) if (!isRecord(e) || !uuid(e.id) || !uuid(e.actorId) || !instant(e.occurredAt) || typeof e.action !== 'string' || typeof e.actorName !== 'string' || typeof e.comment !== 'string' || !isRecord(e.changes)) throw bad()
  return { ...v, account } as AccountDetail
}
function parsePage<T>(v: unknown, parse: (v: unknown) => T): AccountPage<T> {
  if (!isRecord(v) || !Array.isArray(v.items) || v.items.length > 100 || !integer(v.page) || !integer(v.size) || (v.size as number) < 1 || (v.size as number) > 100 || !integer(v.total) || !noSecrets(v)) throw bad()
  return { ...v, items: v.items.map(parse) } as AccountPage<T>
}
export function validatePassword(value: string, confirmation: string): string | null {
  if (value.length < 12 || new TextEncoder().encode(value).length > 72 || value.includes('\0')) return 'Le mot de passe doit contenir au moins 12 caractères et au plus 72 octets UTF-8.'
  return value !== confirmation ? 'Les deux mots de passe doivent être identiques.' : null
}
export async function readAdminContext(signal?: AbortSignal): Promise<AdminContext> {
  const v = await readJson('/api/admin/context', signal)
  if (!isRecord(v) || !uuid(v.userId) || typeof v.displayName !== 'string' || typeof v.administrator !== 'boolean' || typeof v.bootstrapAvailable !== 'boolean' || !noSecrets(v)) throw bad()
  return v as AdminContext
}
export async function readAccounts(q = '', status = '', page = 0, signal?: AbortSignal) {
  const params = new URLSearchParams({ q, page: String(page), size: '20' }); if (status) params.set('status', status)
  return parsePage(await readJson(`/api/admin/users?${params}`, signal), parseAccount)
}
export async function readAccount(id: string, signal?: AbortSignal) { return parseAccountDetail(await readJson(`/api/admin/users/${encodeURIComponent(id)}`, signal), id) }
export async function readAdminInstallations(page = 0, signal?: AbortSignal) {
  return parsePage(await readJson(`/api/admin/installations?page=${page}&size=100`, signal), v => {
    if (!isRecord(v) || !uuid(v.id) || typeof v.name !== 'string' || typeof v.code !== 'string' || typeof v.active !== 'boolean') throw bad()
    return v as AdminInstallation
  })
}
async function post(path: string, body: object, signal?: AbortSignal, key?: string): Promise<unknown> {
  const token = await csrf(signal); let response: Response
  try { response = await fetch(path, { method: 'POST', credentials: 'same-origin', cache: 'no-store', signal,
    headers: { 'Content-Type': 'application/json', [token.headerName]: token.token, ...(key ? { 'Idempotency-Key': key } : {}) }, body: JSON.stringify(body) }) }
  catch (e) { if (signal?.aborted || e instanceof Error && e.name === 'AbortError') throw e; throw new InstallationReadError('network') }
  if (response.status === 401) throw new InstallationReadError('unauthenticated', 401)
  if (response.status === 403) throw new InstallationReadError('forbidden', 403)
  let v: unknown
  try { v = await response.json() } catch { throw new InstallationReadError(response.ok ? 'invalid_response' : 'server', response.status) }
  if (!response.ok) throw new InstallationReadError('server', response.status, isRecord(v) && typeof v.code === 'string' ? v.code : undefined)
  if (!noSecrets(v)) throw bad(); return v
}
export async function createAccount(body: NewAccount, key: string, signal?: AbortSignal): Promise<{ account: Account, alreadyExists: boolean }> {
  const v = await post('/api/admin/users', body, signal, key)
  if (!isRecord(v) || typeof v.alreadyExists !== 'boolean') throw bad()
  const account = parseAccount(v.account); if (account.email !== body.email.trim().toLowerCase()) throw bad()
  return { account, alreadyExists: v.alreadyExists }
}
export async function changeAccount(account: Account, action: 'profile' | 'status' | 'roles' | 'sessions' | 'password', body: Record<string, unknown>, signal?: AbortSignal): Promise<AccountDetail> {
  const v = await post(`/api/admin/users/${account.id}/${action}`, { ...body, expectedVersion: account.version }, signal)
  if (!isRecord(v) || typeof v.alreadyApplied !== 'boolean') throw bad()
  const detail = parseAccountDetail(v.detail, account.id)
  if (detail.account.version !== account.version + (v.alreadyApplied ? 0 : 1)) throw bad()
  return detail
}
export function accountError(cause: unknown): string {
  if (cause instanceof InstallationReadError || cause instanceof SessionError) {
    if (cause.kind === 'unauthenticated') return 'Votre session a expiré. Reconnectez-vous.'
    if (cause.kind === 'forbidden') return 'Cette action est réservée à un administrateur autorisé ; les changements sensibles sur son propre compte sont refusés.'
  }
  if (cause instanceof InstallationReadError) {
    if (cause.code === 'ADMIN_LAST_ADMIN') return 'Le dernier administrateur effectif doit rester actif et habilité.'
    if (cause.code === 'ADMIN_VERSION_CONFLICT') return 'Le compte a changé. Actualisez sa fiche avant de poursuivre.'
    if (cause.code === 'ADMIN_ACCOUNT_CONFLICT') return 'Cet e-mail ou cette demande existe déjà ; aucun compte n’a été écrasé.'
    if (cause.status === 409) return 'La demande est en conflit avec l’état du compte. Actualisez avant de réessayer.'
    if (cause.status === 400) return 'Vérifiez les champs, l’installation et les limites du mot de passe.'
    if (cause.status === 404) return 'Ce compte n’est pas disponible.'
  }
  return 'La lecture ou l’enregistrement ne peut pas être confirmé. Actualisez avant de réessayer.'
}
