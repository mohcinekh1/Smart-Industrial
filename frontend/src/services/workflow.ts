import { InstallationReadError, readJson } from './installations.ts'
import { csrf, SessionError } from './session.ts'
import { isRecord, type AnalysisDetail, type AnalysisEntry } from './analysis-history.ts'

export const alertStatuses = { OPEN: 'À examiner', ACKNOWLEDGED: 'Prise en compte', CLOSED: 'Clôturée après examen' } as const
export const interventionStatuses = { PLANNED: 'Planifiée', IN_PROGRESS: 'En cours', COMPLETED: 'Terminée', CANCELLED: 'Annulée' } as const
export type AlertStatus = keyof typeof alertStatuses
export type InterventionStatus = keyof typeof interventionStatuses
export type Permissions = { userId: string, canReview: boolean, canManage: boolean }
export type Alert = { id: string, installationId: string, analysisId: string, status: AlertStatus, ruleVersion: string,
  createdBy: string, authorName: string, creationComment: string, createdAt: string, updatedAt: string, version: number,
  observedStart: string, observedEnd: string, modelId: string }
export type Intervention = { id: string, installationId: string, alertId: string, title: string, description: string,
  assigneeId: string, assigneeName: string, scheduledAt: string, status: InterventionStatus, report: string | null,
  createdBy: string, createdAt: string, updatedAt: string, version: number }
export type WorkflowEvent = { id: string, action: string, actorId: string, actorName: string, occurredAt: string, fromStatus: string | null, toStatus: string, version: number, comment: string }
export type EventHistory = { items: WorkflowEvent[], hasMore: boolean }
export type WorkflowPage<T> = { items: T[], page: number, size: number, total: number, counts: Record<string, number> }
export type AlertDetail = { alert: Alert, analysis: AnalysisEntry, result: Record<string, unknown>, history: EventHistory, interventions: Intervention[], moreInterventions: boolean, permissions: Permissions }
export type InterventionDetail = { intervention: Intervention, alert: Alert, history: EventHistory, permissions: Permissions }
export type Assignees = { items: { id: string, name: string }[], hasMore: boolean }
export type NewIntervention = { alertId: string, title: string, description: string, assigneeId: string, scheduledAt: string }
export function scheduledInstant(value: string): string {
  if (!/^20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?$/.test(value)) throw new RangeError('Date de planification invalide')
  const at = new Date(`${value}Z`)
  if (!Number.isFinite(at.getTime())) throw new RangeError('Date de planification invalide')
  const iso = at.toISOString()
  if (iso.slice(0, value.length) !== value) throw new RangeError('Date de planification invalide')
  return iso
}
const uuid = (v: unknown) => typeof v === 'string' && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(v)
const date = (v: unknown) => typeof v === 'string' && /(?:Z|[+-]\d\d:\d\d)$/.test(v) && Number.isFinite(Date.parse(v))
const bad = () => new InstallationReadError('invalid_response', 200)
function permissions(v: unknown): Permissions { if (!isRecord(v) || !uuid(v.userId) || v.canReview !== true || typeof v.canManage !== 'boolean') throw bad(); return v as Permissions }
export function parseAlert(v: unknown, site: string): Alert {
  if (!isRecord(v) || !uuid(v.id) || v.installationId !== site || !uuid(v.analysisId) || !uuid(v.createdBy)
    || !Object.hasOwn(alertStatuses, String(v.status)) || !Number.isSafeInteger(v.version) || (v.version as number) < 0
    || ![v.createdAt, v.updatedAt, v.observedStart, v.observedEnd].every(date) || Date.parse(String(v.observedEnd)) <= Date.parse(String(v.observedStart))
    || !['authorName', 'creationComment', 'modelId', 'ruleVersion'].every(k => typeof v[k] === 'string' && v[k] !== '')) throw bad()
  return v as Alert
}
export function parseIntervention(v: unknown, site: string): Intervention {
  if (!isRecord(v) || !uuid(v.id) || v.installationId !== site || !uuid(v.alertId) || !uuid(v.createdBy) || !uuid(v.assigneeId)
    || !Object.hasOwn(interventionStatuses, String(v.status)) || !Number.isSafeInteger(v.version) || (v.version as number) < 0
    || ![v.createdAt, v.updatedAt, v.scheduledAt].every(date) || !['title', 'description', 'assigneeName'].every(k => typeof v[k] === 'string')
    || !(v.report === null || typeof v.report === 'string') || v.status === 'COMPLETED' && (typeof v.report !== 'string' || v.report.trim().length < 10)) throw bad()
  return v as Intervention
}
function history(v: unknown): EventHistory {
  if (!isRecord(v) || typeof v.hasMore !== 'boolean' || !Array.isArray(v.items) || v.items.length > 100
    || !v.items.every(e => isRecord(e) && uuid(e.id) && uuid(e.actorId) && date(e.occurredAt) && typeof e.actorName === 'string' && typeof e.comment === 'string'
      && typeof e.action === 'string' && typeof e.toStatus === 'string' && (e.fromStatus === null || typeof e.fromStatus === 'string') && Number.isSafeInteger(e.version))) throw bad()
  return v as EventHistory
}
function page<T>(v: unknown, parse: (v: unknown) => T, states: object): WorkflowPage<T> {
  if (!isRecord(v) || !Array.isArray(v.items) || v.items.length > 50 || !Number.isSafeInteger(v.page) || (v.page as number) < 0
    || !Number.isSafeInteger(v.size) || (v.size as number) < 1 || (v.size as number) > 50 || !Number.isSafeInteger(v.total) || (v.total as number) < 0 || !isRecord(v.counts)
    || !Object.keys(states).every(k => Number.isSafeInteger((v.counts as Record<string, unknown>)[k]) && ((v.counts as Record<string, number>)[k]) >= 0)) throw bad()
  return { ...v, items: v.items.map(parse) } as WorkflowPage<T>
}
export function canRaiseAlert(detail: AnalysisDetail): boolean {
  return detail.analysis.task === 'ANOMALY' && detail.analysis.status === 'SUCCEEDED' && detail.analysis.inputScope === 'PVDAQ_SITE'
    && detail.analysis.modelId === 'pvdaq2107-model1-v2' && detail.result.isAnomaly === true
}
const base = (site: string) => `/api/v1/installations/${encodeURIComponent(site)}`
export async function readWorkflowAccess(site: string, signal?: AbortSignal) { return permissions(await readJson(`${base(site)}/workflow/access`, signal)) }
export async function readAlerts(site: string, status = '', index = 0, signal?: AbortSignal) {
  const params = new URLSearchParams({ page: String(index), size: '20' }); if (status) params.set('status', status)
  return page(await readJson(`${base(site)}/alerts?${params}`, signal), v => parseAlert(v, site), alertStatuses)
}
export async function readInterventions(site: string, status = '', index = 0, alert?: string, signal?: AbortSignal) {
  const params = new URLSearchParams({ page: String(index), size: '20' }); if (status) params.set('status', status); if (alert) params.set('alertId', alert)
  return page(await readJson(`${base(site)}/maintenance?${params}`, signal), v => parseIntervention(v, site), interventionStatuses)
}
export async function readAlert(site: string, id: string, signal?: AbortSignal): Promise<AlertDetail> {
  const v = await readJson(`${base(site)}/alerts/${encodeURIComponent(id)}`, signal)
  if (!isRecord(v) || !isRecord(v.analysis) || !isRecord(v.result) || !Array.isArray(v.interventions) || v.interventions.length > 20 || typeof v.moreInterventions !== 'boolean') throw bad()
  const alert = parseAlert(v.alert, site)
  if (alert.id !== id || v.analysis.id !== alert.analysisId || v.analysis.contextInstallationId !== site || v.analysis.task !== 'ANOMALY' || v.analysis.inputScope !== 'PVDAQ_SITE' || v.result.isAnomaly !== true) throw bad()
  const interventions = v.interventions.map(x => parseIntervention(x, site)); if (interventions.some(x => x.alertId !== id)) throw bad()
  return { ...v, alert, interventions, permissions: permissions(v.permissions), history: history(v.history) } as AlertDetail
}
export async function readIntervention(site: string, id: string, signal?: AbortSignal): Promise<InterventionDetail> {
  const v = await readJson(`${base(site)}/maintenance/${encodeURIComponent(id)}`, signal); if (!isRecord(v)) throw bad()
  const intervention = parseIntervention(v.intervention, site), alert = parseAlert(v.alert, site)
  if (intervention.id !== id || intervention.alertId !== alert.id) throw bad()
  return { intervention, alert, history: history(v.history), permissions: permissions(v.permissions) }
}
export async function readAssignees(site: string, signal?: AbortSignal): Promise<Assignees> {
  const v = await readJson(`${base(site)}/maintenance/assignees`, signal)
  if (!isRecord(v) || !Array.isArray(v.items) || v.items.length > 200 || typeof v.hasMore !== 'boolean'
    || !v.items.every(x => isRecord(x) && uuid(x.id) && typeof x.name === 'string')) throw bad()
  return v as Assignees
}
async function post(site: string, path: string, body: object, signal?: AbortSignal, key?: string): Promise<unknown> {
  const token = await csrf(signal); let response: Response
  try { response = await fetch(`${base(site)}${path}`, { method: 'POST', credentials: 'same-origin', cache: 'no-store', signal,
    headers: { 'Content-Type': 'application/json', [token.headerName]: token.token, ...(key ? { 'Idempotency-Key': key } : {}) }, body: JSON.stringify(body) }) }
  catch (e) { if (signal?.aborted || e instanceof Error && e.name === 'AbortError') throw e; throw new InstallationReadError('network') }
  if (response.status === 401) throw new InstallationReadError('unauthenticated', 401)
  if (response.status === 403) throw new InstallationReadError('forbidden', 403)
  let v: unknown
  try { v = await response.json() } catch { throw new InstallationReadError(response.ok ? 'invalid_response' : 'server', response.status) }
  if (!response.ok) throw new InstallationReadError('server', response.status, isRecord(v) && typeof v.code === 'string' ? v.code : undefined)
  return v
}
export async function createAlert(site: string, analysisId: string, comment: string, signal?: AbortSignal): Promise<{ item: Alert, alreadyExists: boolean }> {
  const v = await post(site, '/alerts', { analysisId, comment }, signal)
  if (!isRecord(v) || typeof v.alreadyExists !== 'boolean') throw bad(); return { item: parseAlert(v.item, site), alreadyExists: v.alreadyExists }
}
export async function createIntervention(site: string, body: NewIntervention, key: string, signal?: AbortSignal): Promise<{ item: Intervention, alreadyExists: boolean }> {
  const v = await post(site, '/maintenance', body, signal, key)
  if (!isRecord(v) || typeof v.alreadyExists !== 'boolean') throw bad(); const item = parseIntervention(v.item, site)
  if (item.alertId !== body.alertId) throw bad(); return { item, alreadyExists: v.alreadyExists }
}
export async function alertAction(site: string, item: Alert, action: string, comment: string, signal?: AbortSignal) {
  const result = parseAlert(await post(site, `/alerts/${item.id}/actions`, { action, expectedVersion: item.version, comment }, signal), site)
  if (result.id !== item.id || result.version !== item.version + 1) throw bad(); return result
}
export async function interventionAction(site: string, item: Intervention, action: string, comment: string, signal?: AbortSignal) {
  const result = parseIntervention(await post(site, `/maintenance/${item.id}/actions`, { action, expectedVersion: item.version, comment }, signal), site)
  if (result.id !== item.id || result.version !== item.version + 1) throw bad(); return result
}
export function workflowError(cause: unknown): string {
  if (cause instanceof SessionError && cause.kind === 'unauthenticated') return 'Votre session a expiré. Reconnectez-vous pour poursuivre.'
  if (cause instanceof SessionError && cause.kind === 'forbidden') return 'Votre session doit être renouvelée avant cette action.'
  if (cause instanceof InstallationReadError) {
    if (cause.kind === 'unauthenticated') return 'Votre session a expiré. Reconnectez-vous pour poursuivre.'
    if (cause.kind === 'forbidden') return 'Votre rôle ou votre affectation ne permet pas cette action sur cette installation.'
    if (cause.status === 404) return 'Cet élément n’est pas disponible dans cette installation.'
    if (cause.status === 409) return 'L’état a changé, ou une intervention active existe déjà. Actualisez la fiche avant de poursuivre.'
    if (cause.status === 422) return 'Cette analyse ne permet pas d’ouvrir une alerte PVDAQ.'
    if (cause.status === 400) return 'Vérifiez les champs obligatoires et les dates.'
  }
  return 'L’enregistrement ou la lecture ne peut pas être confirmé. Actualisez avant de réessayer.'
}
