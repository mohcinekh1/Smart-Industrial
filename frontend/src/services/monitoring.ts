import { InstallationReadError, readJson } from './installations.ts'

export type MonitorObservation = {
  observedAt: string, intervalEnd: string | null, receivedAt: string | null,
  valueNumeric: number | null, valueEnum: string | null, valueBoolean: boolean | null,
  qualityStatus: 'VALID' | 'MISSING' | 'INVALID', qualityReason: string | null
}
export type MonitorSnapshot = {
  installationId: string, equipmentId: string, sensorId: string, sourceId: string, snapshotAt: string,
  sourceKind: string, generationMethod: string | null, canonicalUnit: string | null,
  expectedIntervalSeconds: number | null, sourceActive: boolean, sensorActive: boolean,
  observation: MonitorObservation | null
}
/** Age at the time of the server snapshot; no industrial freshness threshold is inferred. */
export function describeObservationAge(snapshotAt: string, observedAt: string): string {
  const seconds = Math.floor((Date.parse(snapshotAt) - Date.parse(observedAt)) / 1000)
  if (!Number.isFinite(seconds)) return 'Âge indisponible'
  if (seconds < 0) return 'Date future : horloge à vérifier'
  if (seconds < 60) return 'Moins d’une minute'
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h`
  const days = Math.floor(seconds / 86400)
  return `${days} ${days === 1 ? 'jour' : 'jours'}`
}
const record = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v)
const nullableString = (v: unknown): boolean => typeof v === 'string' || v === null
const instant = (v: unknown): boolean => typeof v === 'string' && Number.isFinite(Date.parse(v))
function observation(v: unknown): v is MonitorObservation {
  return record(v) && instant(v.observedAt) && (v.intervalEnd === null || instant(v.intervalEnd))
    && (v.receivedAt === null || instant(v.receivedAt))
    && (v.valueNumeric === null || (typeof v.valueNumeric === 'number' && Number.isFinite(v.valueNumeric)))
    && nullableString(v.valueEnum) && (typeof v.valueBoolean === 'boolean' || v.valueBoolean === null)
    && ['VALID', 'MISSING', 'INVALID'].includes(String(v.qualityStatus)) && nullableString(v.qualityReason)
}
function snapshot(v: unknown): v is MonitorSnapshot {
  return record(v) && typeof v.installationId === 'string' && typeof v.equipmentId === 'string'
    && typeof v.sensorId === 'string' && typeof v.sourceId === 'string' && instant(v.snapshotAt)
    && typeof v.sourceKind === 'string' && nullableString(v.generationMethod) && nullableString(v.canonicalUnit)
    && (v.expectedIntervalSeconds === null || (Number.isInteger(v.expectedIntervalSeconds) && Number(v.expectedIntervalSeconds) > 0))
    && typeof v.sourceActive === 'boolean' && typeof v.sensorActive === 'boolean'
    && (v.observation === null || observation(v.observation))
}

export async function readMonitorSnapshot(site: string, equipment: string, sensor: string, source: string,
  signal?: AbortSignal, fetchImpl: typeof fetch = fetch): Promise<MonitorSnapshot> {
  const path = `/api/v1/installations/${encodeURIComponent(site)}/equipment/${encodeURIComponent(equipment)}`
    + `/sensors/${encodeURIComponent(sensor)}/monitoring?${new URLSearchParams({ sourceId: source })}`
  const data = await readJson(path, signal, fetchImpl)
  if (!snapshot(data) || data.installationId !== site || data.equipmentId !== equipment || data.sensorId !== sensor || data.sourceId !== source) {
    throw new InstallationReadError('invalid_response', 200)
  }
  return data
}
