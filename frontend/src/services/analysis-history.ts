import { InstallationReadError, readJson } from './installations.ts'

export type AnalysisTask = 'ANOMALY' | 'CLASSIFICATION' | 'FORECAST'
export type AnalysisStatus = 'SUCCEEDED' | 'ABSTAINED' | 'FAILED'
export type AnalysisStamp = { analysisId: string, recordedAt: string, historyStatus: AnalysisStatus, archivedReplay: boolean }
export type AnalysisEntry = {
  id: string, contextInstallationId: string, requestedBy: string, authorName: string, task: AnalysisTask, status: AnalysisStatus,
  inputScope: 'PVDAQ_SITE' | 'PV_REUNION_EXPERIMENT', sourceId: string | null, datasetReference: string,
  modelId: string, modelSha256: string | null, scientificStatus: string, reason: string | null,
  startedAt: string, recordedAt: string, dataStart: string, dataEnd: string, preview: Record<string, unknown>,
}
export type AnalysisPage = { items: AnalysisEntry[], nextCursor: string | null, counts: { total: number, succeeded: number, abstained: number, failed: number } }
export type AnalysisDetail = { analysis: AnalysisEntry, request: Record<string, unknown>, inputs: Record<string, unknown>, result: Record<string, unknown>, inputSha256: string, resultSha256: string, schemaVersion: 1 }
export type HistoryFilters = { task?: AnalysisTask, status?: AnalysisStatus, from?: string, to?: string, cursor?: string, size?: number }
export const analysisLabels: Record<AnalysisTask, string> = { ANOMALY: 'M1 · Anomalies', CLASSIFICATION: 'M2 · Normal / ombrage', FORECAST: 'M3 · Prévision à 15 min' }
export const statusLabels: Record<AnalysisStatus, string> = { SUCCEEDED: 'Calculée', ABSTAINED: 'Abstention', FAILED: 'Échec technique' }
export const HISTORY_SAVED = 'siip:diagnostic-recorded'
export function isRecord(v: unknown): v is Record<string, unknown> { return typeof v === 'object' && v !== null && !Array.isArray(v) }
const uuid = (v: unknown): v is string => typeof v === 'string' && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(v)
const instant = (v: unknown): v is string => typeof v === 'string' && /(?:Z|[+-]\d\d:\d\d)$/.test(v) && Number.isFinite(Date.parse(v))
const hash = (v: unknown) => typeof v === 'string' && /^[a-f0-9]{64}$/.test(v)
const bad = () => new InstallationReadError('invalid_response', 200)
const statuses = Object.keys(statusLabels)
const models: Record<AnalysisTask, string> = { ANOMALY: 'pvdaq2107-model1-v2', CLASSIFICATION: 'model2_pv_reunion_v1', FORECAST: 'pvdaq2107-forecast-v1' }
function finiteTree(v: unknown): boolean { return typeof v === 'number' ? Number.isFinite(v) : Array.isArray(v) ? v.every(finiteTree) : isRecord(v) ? Object.values(v).every(finiteTree) : true }

export function recordedStamp(value: unknown): AnalysisStamp {
  if (!isRecord(value) || !uuid(value.analysisId) || !instant(value.recordedAt) || !statuses.includes(String(value.historyStatus)) || typeof value.archivedReplay !== 'boolean') throw bad()
  return value as unknown as AnalysisStamp
}
export function notifyRecorded(site: string, value: unknown) {
  if (typeof window === 'undefined' || !isRecord(value) || !uuid(value.analysisId) || !instant(value.recordedAt)) return
  window.dispatchEvent(new CustomEvent(HISTORY_SAVED, { detail: { site, analysisId: value.analysisId } }))
}
function entry(value: unknown, site: string): AnalysisEntry {
  if (!isRecord(value) || !uuid(value.id) || value.contextInstallationId !== site || !uuid(value.requestedBy) || typeof value.authorName !== 'string'
    || !Object.hasOwn(models, String(value.task)) || typeof value.modelId !== 'string' || !/^[a-zA-Z0-9_.-]{1,128}$/.test(value.modelId) || !statuses.includes(String(value.status))
    || ![value.startedAt, value.recordedAt, value.dataStart, value.dataEnd].every(instant) || Date.parse(String(value.dataEnd)) <= Date.parse(String(value.dataStart))
    || typeof value.datasetReference !== 'string' || typeof value.scientificStatus !== 'string'
    || !(value.modelSha256 === null || hash(value.modelSha256)) || !(value.reason === null || typeof value.reason === 'string')
    || !isRecord(value.preview) || !finiteTree(value.preview)) throw bad()
  if (value.task === 'CLASSIFICATION' ? value.inputScope !== 'PV_REUNION_EXPERIMENT' || value.sourceId !== null : value.inputScope !== 'PVDAQ_SITE' || !uuid(value.sourceId)) throw bad()
  if (value.status === 'SUCCEEDED' && !hash(value.modelSha256)) throw bad()
  if (value.status !== 'SUCCEEDED' && typeof value.reason !== 'string') throw bad()
  return value as AnalysisEntry
}
export function parseAnalysisPage(value: unknown, site: string): AnalysisPage {
  if (!isRecord(value) || !Array.isArray(value.items) || value.items.length > 50 || !isRecord(value.counts)
    || !['total', 'succeeded', 'abstained', 'failed'].every(k => Number.isSafeInteger(value.counts && (value.counts as Record<string, unknown>)[k]) && ((value.counts as Record<string, number>)[k]) >= 0)
    || !(value.nextCursor === null || typeof value.nextCursor === 'string' && value.nextCursor.length <= 220)) throw bad()
  const counts = value.counts as AnalysisPage['counts']
  if (counts.total !== counts.succeeded + counts.abstained + counts.failed) throw bad()
  return { items: value.items.map(v => entry(v, site)), nextCursor: value.nextCursor as string | null, counts }
}
export function parseAnalysisDetail(value: unknown, site: string, id: string): AnalysisDetail {
  if (!isRecord(value) || value.schemaVersion !== 1 || !isRecord(value.request) || !isRecord(value.inputs) || !isRecord(value.result)
    || !hash(value.inputSha256) || !hash(value.resultSha256) || !finiteTree(value.inputs) || !finiteTree(value.result)) throw bad()
  const analysis = entry(value.analysis, site)
  if (analysis.id !== id) throw bad()
  if (analysis.status !== 'FAILED') {
    if (value.result[analysis.task === 'ANOMALY' ? 'modelId' : 'model_id'] !== analysis.modelId) throw bad()
    if (analysis.modelSha256 !== null && value.result[analysis.task === 'ANOMALY' ? 'modelSha256' : 'model_sha256'] !== analysis.modelSha256) throw bad()
  }
  return { ...value, analysis } as AnalysisDetail
}
export async function readAnalysisPage(site: string, filters: HistoryFilters = {}, signal?: AbortSignal): Promise<AnalysisPage> {
  const { size = 20 } = filters
  if (size < 1 || size > 50 || !Number.isInteger(size)) throw new RangeError('Pagination invalide')
  const params = new URLSearchParams({ size: String(size) })
  for (const key of ['task', 'status', 'from', 'to', 'cursor'] as const) if (filters[key]) params.set(key, filters[key]!)
  return parseAnalysisPage(await readJson(`/api/v1/installations/${encodeURIComponent(site)}/diagnostics/history?${params}`, signal), site)
}
export async function readAnalysisDetail(site: string, id: string, signal?: AbortSignal): Promise<AnalysisDetail> {
  if (!uuid(id)) throw new RangeError('Analyse invalide')
  return parseAnalysisDetail(await readJson(`/api/v1/installations/${encodeURIComponent(site)}/diagnostics/history/${encodeURIComponent(id)}`, signal), site, id)
}
