import { InstallationReadError, readJson } from './installations.ts'
import { csrf } from './session.ts'
import { recordedStamp, notifyRecorded, type AnalysisStamp } from './analysis-history.ts'

export type DiagnosticInterval = { lastIntervalUtc: string, localDay: string, localTime: string, complete: boolean, irradiance: number | null }
export type DiagnosticContext = { available: boolean, inferenceConfigured: boolean, sourceId: string | null, modelId: string,
  scientificStatus: string, sourceKind: string, generationMethod: string, datasetVersion: string | null,
  recommendedWindowLastInterval: string | null, intervals: DiagnosticInterval[] }
export type DiagnosticResult = { installationId: string, sourceId: string, requestedLastInterval: string,
  status: 'SCORED' | 'ABSTAINED', reason: string | null, modelId: string, scientificStatus: string,
  sourceKind: string, generationMethod: string, modelSha256: string | null, correlationId: string,
  windowStartUtc: string, windowEndExclusiveUtc: string, observedPowerKw: number | null, expectedPowerKw: number | null,
  relativePowerDeficit: number | null, meanRelativePowerDeficit: number | null,
  score: number | null, scoreThreshold: number | null, isAnomaly: boolean | null, baselineFlag: boolean | null } & AnalysisStamp
const status = 'OFFLINE_CANDIDATE_NOT_OPERATIONALLY_VALIDATED'
function record(v: unknown): v is Record<string, unknown> { return typeof v === 'object' && v !== null && !Array.isArray(v) }
function instant(v: unknown): v is string { return typeof v === 'string' && Number.isFinite(Date.parse(v)) && /(?:Z|[+-]\d\d:\d\d)$/.test(v) }
function finite(v: unknown): v is number { return typeof v === 'number' && Number.isFinite(v) }
function provenance(v: Record<string, unknown>) { return v.modelId === 'pvdaq2107-model1-v2' && v.scientificStatus === status && v.sourceKind === 'PUBLIC_DATASET' && v.generationMethod === 'DATASET_REPLAY' }

export function parseDiagnosticContext(value: unknown): DiagnosticContext {
  if (!record(value) || !provenance(value) || typeof value.available !== 'boolean' || typeof value.inferenceConfigured !== 'boolean'
    || !(value.sourceId === null || typeof value.sourceId === 'string') || !(value.datasetVersion === null || typeof value.datasetVersion === 'string')
    || !(value.recommendedWindowLastInterval === null || instant(value.recommendedWindowLastInterval))
    || !Array.isArray(value.intervals) || value.intervals.length > 192 || !value.intervals.every(i => record(i)
      && instant(i.lastIntervalUtc) && typeof i.localDay === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(i.localDay)
      && typeof i.localTime === 'string' && typeof i.complete === 'boolean' && (i.irradiance === null || finite(i.irradiance)))) {
    throw new InstallationReadError('invalid_response', 200)
  }
  if ((value.available && !value.sourceId) || (value.recommendedWindowLastInterval !== null
    && !value.intervals.some(i => record(i) && i.lastIntervalUtc === value.recommendedWindowLastInterval))) throw new InstallationReadError('invalid_response', 200)
  return value as DiagnosticContext
}

export function parseDiagnosticResult(value: unknown, site: string, source: string, at: string): DiagnosticResult {
  if (!record(value) || !provenance(value) || value.installationId !== site || value.sourceId !== source
    || !instant(value.requestedLastInterval) || Date.parse(value.requestedLastInterval) !== Date.parse(at)
    || !instant(value.windowStartUtc) || !instant(value.windowEndExclusiveUtc) || typeof value.correlationId !== 'string'
    || Date.parse(value.windowStartUtc) !== Date.parse(at) - 45 * 60000 || Date.parse(value.windowEndExclusiveUtc) !== Date.parse(at) + 15 * 60000) {
    throw new InstallationReadError('invalid_response', 200)
  }
  if (value.status === 'SCORED') {
    if (!['observedPowerKw', 'expectedPowerKw', 'relativePowerDeficit', 'meanRelativePowerDeficit', 'score', 'scoreThreshold'].every(k => finite(value[k]))
      || (value.expectedPowerKw as number) <= 0 || typeof value.isAnomaly !== 'boolean' || typeof value.baselineFlag !== 'boolean'
      || typeof value.modelSha256 !== 'string' || !/^[a-f0-9]{64}$/.test(value.modelSha256)) throw new InstallationReadError('invalid_response', 200)
  } else if (value.status !== 'ABSTAINED' || typeof value.reason !== 'string' || value.isAnomaly !== null) {
    throw new InstallationReadError('invalid_response', 200)
  }
  if (recordedStamp(value).historyStatus !== (value.status === 'ABSTAINED' ? 'ABSTAINED' : 'SUCCEEDED')) throw new InstallationReadError('invalid_response', 200)
  return value as DiagnosticResult
}

export async function readDiagnosticContext(site: string, signal?: AbortSignal): Promise<DiagnosticContext> {
  return parseDiagnosticContext(await readJson(`/api/v1/installations/${encodeURIComponent(site)}/diagnostics/pv/context`, signal))
}

export async function analyzePvWindow(site: string, source: string, at: string, signal?: AbortSignal): Promise<DiagnosticResult> {
  if (!site || !source || !instant(at)) throw new RangeError('Fenêtre invalide')
  const token = await csrf(signal)
  let response: Response
  try {
    response = await fetch(`/api/v1/installations/${encodeURIComponent(site)}/diagnostics/pv`, {
      method: 'POST', credentials: 'same-origin', cache: 'no-store', signal,
      headers: { 'Content-Type': 'application/json', Accept: 'application/json', [token.headerName]: token.token, 'Idempotency-Key': crypto.randomUUID() },
      body: JSON.stringify({ sourceId: source, windowLastInterval: at }),
    })
  } catch (error) {
    if (signal?.aborted || (error instanceof Error && error.name === 'AbortError')) throw error
    throw new InstallationReadError('network')
  }
  if (response.status === 401) throw new InstallationReadError('unauthenticated', 401)
  if (response.status === 403) throw new InstallationReadError('forbidden', 403)
  let value: unknown
  try { value = await response.json() } catch { if (!response.ok) throw new InstallationReadError('server', response.status); throw new InstallationReadError('invalid_response', 200) }
  notifyRecorded(site, value)
  if (!response.ok) throw new InstallationReadError('server', response.status, record(value) && typeof value.code === 'string' ? value.code : undefined)
  return parseDiagnosticResult(value, site, source, at)
}
