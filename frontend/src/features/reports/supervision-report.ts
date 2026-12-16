import { readInstallation, type Installation } from '../../services/installations.ts'
import { loadPvdaqDaySnapshot, type PvdaqDaySnapshot } from '../dashboard/pvdaq-connected-api.ts'
import { assemblePvdaqDay, PVDAQ_DAYS, PVDAQ_SIGNALS } from '../dashboard/pvdaq-connected-data.ts'
import { summarize } from '../dashboard/dashboard-data.ts'

export function reportDays(first: string, last: string): string[] {
  const start = (PVDAQ_DAYS as readonly string[]).indexOf(first)
  const end = (PVDAQ_DAYS as readonly string[]).indexOf(last)
  if (start < 0 || end < start) throw new Error('Choisir une période du 20 au 22 octobre 2024, avec la fin après le début.')
  return PVDAQ_DAYS.slice(start, end + 1)
}

export function buildSupervisionReport(installation: Installation, days: PvdaqDaySnapshot[], generatedAt: string) {
  if (installation.code !== 'pvdaq-2107-2024-public' || installation.timeZone !== 'America/Los_Angeles') throw new Error('Installation hors du périmètre qualifié de ce rapport.')
  if (!days.length || !Number.isFinite(Date.parse(generatedAt))) throw new Error('Rapport incomplet.')
  const expected = reportDays(days[0].day, days.at(-1)!.day)
  const source = days[0].source
  if (source.code !== 'pvdaq-2107-prepared-2024') throw new Error('Source hors du périmètre qualifié de ce rapport.')
  if (days.length !== expected.length || days.some((day, index) => day.day !== expected[index] || day.observations.length !== 96
    || day.source.id !== source.id || day.source.code !== source.code || day.source.version !== source.version
    || day.source.timestampTimeZone !== source.timestampTimeZone || day.source.sourceKind !== 'PUBLIC_DATASET'
    || day.source.generationMethod !== 'DATASET_REPLAY')) throw new Error('Journées ou versions de source incompatibles.')
  const validatedDays = days.map(day => ({ ...day, observations: assemblePvdaqDay(day.day, day.channels) }))
  const observations = validatedDays.flatMap(day => day.observations)
  const quality = PVDAQ_SIGNALS.map((signal, index) => {
    const points = days.flatMap(day => day.channels[index])
    const valid = points.filter(point => point.qualityStatus === 'VALID').length
    const missing = points.filter(point => point.qualityStatus === 'MISSING').length
    const invalid = points.filter(point => point.qualityStatus === 'INVALID').length
    return { code: signal.code, unit: signal.unit, valid, missing, invalid, notReceived: observations.length - points.length }
  })
  return {
    schemaVersion: 1, installation, generatedAt, source,
    firstDay: days[0].day, lastDay: days.at(-1)!.day, intervalMinutes: 15, expectedSlots: observations.length,
    summary: summarize(observations, 15), quality,
    days: validatedDays.map(day => ({ day: day.day, ...summarize(day.observations, 15) })),
  }
}
export type SupervisionReport = ReturnType<typeof buildSupervisionReport>

/** Only existing, authorized Spring reads; no fixture, SQL write or AI inference. */
export async function loadSupervisionReport(site: string, first: string, last: string, signal: AbortSignal) {
  const dates = reportDays(first, last)
  const installation = await readInstallation(site, signal)
  if (installation.code !== 'pvdaq-2107-2024-public') throw new Error('Rapport limité à l’extrait PVDAQ qualifié.')
  const days = await Promise.all(dates.map(day => loadPvdaqDaySnapshot(site, day, signal)))
  // Recheck the permission after the bounded batch, including before a requested print.
  const latest = await readInstallation(site, signal)
  return buildSupervisionReport(latest, days, new Date().toISOString())
}
