import { InstallationReadError, readJson } from './installations.ts'

export type EquipmentRecord = { id: string, typeId: string, code: string, name: string, active: boolean }
export type SensorRecord = { id: string, code: string, name: string, canonicalUnit: string | null, dimension: string, active: boolean }
export type Page<T> = { items: T[], page: number, size: number }
export type SensorSource = { id: string, code: string, version: number, sourceKind: string, generationMethod: string | null, timestampTimeZone: string, active: boolean }
export type Observation = { observedAt: string, intervalEnd: string | null, aggregation: string, valueNumeric: number | null, valueEnum: string | null, valueBoolean: boolean | null, qualityStatus: string, qualityReason: string | null, canonicalUnit: string | null, sourceKind: string, generationMethod: string | null }
export type ObservationPage = { items: Observation[], nextAfter: string | null }
function record(value: unknown): value is Record<string, unknown> { return typeof value === 'object' && value !== null && !Array.isArray(value) }
function equipment(value: unknown): value is EquipmentRecord {
  return record(value) && typeof value.id === 'string' && typeof value.typeId === 'string' && typeof value.code === 'string'
    && typeof value.name === 'string' && typeof value.active === 'boolean'
}
function sensor(value: unknown): value is SensorRecord {
  return record(value) && typeof value.id === 'string' && typeof value.code === 'string' && typeof value.name === 'string'
    && (typeof value.canonicalUnit === 'string' || value.canonicalUnit === null) && typeof value.dimension === 'string' && typeof value.active === 'boolean'
}
function source(value: unknown): value is SensorSource {
  return record(value) && typeof value.id === 'string' && typeof value.code === 'string' && Number.isInteger(value.version)
    && typeof value.sourceKind === 'string' && (typeof value.generationMethod === 'string' || value.generationMethod === null)
    && typeof value.timestampTimeZone === 'string' && typeof value.active === 'boolean'
}
function observation(value: unknown): value is Observation {
  return record(value) && typeof value.observedAt === 'string' && (typeof value.intervalEnd === 'string' || value.intervalEnd === null) && typeof value.aggregation === 'string' && (typeof value.valueNumeric === 'number' || value.valueNumeric === null)
    && (typeof value.valueEnum === 'string' || value.valueEnum === null) && (typeof value.valueBoolean === 'boolean' || value.valueBoolean === null)
    && typeof value.qualityStatus === 'string' && (typeof value.qualityReason === 'string' || value.qualityReason === null)
    && (typeof value.canonicalUnit === 'string' || value.canonicalUnit === null) && typeof value.sourceKind === 'string'
    && (typeof value.generationMethod === 'string' || value.generationMethod === null)
}
async function list<T>(path: string, valid: (value: unknown) => value is T, page: number, signal?: AbortSignal): Promise<Page<T>> {
  if (!Number.isInteger(page) || page < 0 || page > 10000) throw new RangeError('Pagination invalide')
  const data = await readJson(`${path}?page=${page}&size=50`, signal)
  if (!record(data) || !Array.isArray(data.items) || !data.items.every(valid) || !Number.isInteger(data.page) || !Number.isInteger(data.size)) {
    throw new InstallationReadError('invalid_response', 200)
  }
  return data as Page<T>
}
export function readEquipment(site: string, page = 0, signal?: AbortSignal): Promise<Page<EquipmentRecord>> {
  return list(`/api/v1/installations/${encodeURIComponent(site)}/equipment`, equipment, page, signal)
}
export function readSensors(site: string, id: string, page = 0, signal?: AbortSignal): Promise<Page<SensorRecord>> {
  return list(`/api/v1/installations/${encodeURIComponent(site)}/equipment/${encodeURIComponent(id)}/sensors`, sensor, page, signal)
}
export function readSensorSources(site: string, equipmentId: string, sensorId: string, page = 0, signal?: AbortSignal): Promise<Page<SensorSource>> {
  return list(`/api/v1/installations/${encodeURIComponent(site)}/equipment/${encodeURIComponent(equipmentId)}/sensors/${encodeURIComponent(sensorId)}/sources`, source, page, signal)
}
export async function readObservations(site: string, sensorId: string, sourceId: string, from: string, to: string, after?: string, signal?: AbortSignal): Promise<ObservationPage> {
  const query = new URLSearchParams({ sourceId, sensorId, from, to, size: '100' })
  if (after) query.set('after', after)
  const data = await readJson(`/api/v1/installations/${encodeURIComponent(site)}/measurements?${query}`, signal)
  if (!record(data) || !Array.isArray(data.items) || !data.items.every(observation) || !(typeof data.nextAfter === 'string' || data.nextAfter === null)) {
    throw new InstallationReadError('invalid_response', 200)
  }
  return data as ObservationPage
}
