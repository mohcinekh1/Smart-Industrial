import { readEquipment, readSensors, readSensorSources, readObservations, type Observation as ApiObservation, type SensorSource } from '../../services/equipment.ts'
import type { Observation } from '../../shared/types.ts'
import { PVDAQ_SIGNALS, assemblePvdaqDay, dayBounds } from './pvdaq-connected-data.ts'

export async function loadPvdaqDay(site: string, day: string, signal: AbortSignal) {
  return (await loadPvdaqDaySnapshot(site, day, signal)).observations
}

export type PvdaqDaySnapshot = { day: string, observations: Observation[], source: SensorSource, channels: ApiObservation[][] }

/** Preserve the admitted quality states and source version for an auditable report. */
export async function loadPvdaqDaySnapshot(site: string, day: string, signal: AbortSignal): Promise<PvdaqDaySnapshot> {
  const { from, to } = dayBounds(day)
  const equipment = await readEquipment(site, 0, signal)
  if (equipment.items.length >= equipment.size) throw new Error('Le référentiel doit tenir sur une page pour ce premier pilote.')
  const groups = await Promise.all(equipment.items.map(item => readSensors(site, item.id, 0, signal).then(page => ({ item, page }))))
  if (groups.some(group => group.page.items.length >= group.page.size)) throw new Error('Liste de capteurs trop longue pour ce pilote.')
  const mappings = PVDAQ_SIGNALS.map(expected => {
    const matches = groups.flatMap(group => group.page.items.filter(sensor => sensor.code === expected.code).map(sensor => ({ sensor, equipmentId: group.item.id })))
    if (matches.length !== 1 || matches[0].sensor.canonicalUnit !== expected.unit) throw new Error('Capteur requis absent, ambigu ou unité différente.')
    return matches[0]
  })
  const sources = await Promise.all(mappings.map(mapping => readSensorSources(site, mapping.equipmentId, mapping.sensor.id, 0, signal)))
  const selectedSources = sources.map(page => {
    if (page.items.length >= page.size) throw new Error('Liste de sources trop longue pour ce pilote.')
    const matches = page.items.filter(source => source.code === 'pvdaq-2107-prepared-2024' && source.sourceKind === 'PUBLIC_DATASET' && source.generationMethod === 'DATASET_REPLAY')
    if (matches.length !== 1) throw new Error('Source PVDAQ absente ou ambiguë.')
    return matches[0]
  })
  const source = selectedSources[0]
  if (!selectedSources.every(value => value.id === source.id && value.version === source.version && value.timestampTimeZone === source.timestampTimeZone)) throw new Error('Les capteurs ne partagent pas la même source/version.')
  const pages = await Promise.all(mappings.map((mapping, index) => readObservations(site, mapping.sensor.id, selectedSources[index].id, from, to, undefined, signal)))
  if (pages.some(page => page.nextAfter !== null)) throw new Error('Données paginées : la journée ne peut pas être traitée complètement.')
  const channels = pages.map(page => page.items)
  return { day, observations: assemblePvdaqDay(day, channels), channels, source }
}
