import { InstallationReadError, readJson } from './installations.ts'
import { csrf } from './session.ts'

export type SolarConditions = { poa_w_m2: number, ambient_temperature_c: number, wind_speed_m_s: number }
export type SimulationProfile = {
  profile_id: string, profile_sha256: string, scientific_status: string, pvlib_version: string,
  hardware: { module_count: number, inverter_count: number, module_model: string, inverter_model: string },
  parameters: Record<string, number>, parameter_provenance: Record<string, { unit: string, status: string, source: string, note: string }>,
  review: { status: string, field_validated: false, notice: string }, limitations: string[],
}
export type SolarOutput = { inputs: SolarConditions, ac_power_kw: number, dc_power_kw: number, dc_after_losses_kw: number,
  estimated_cell_temperature_c: number, ac_limit_kw: number, inverter_clipped: boolean }
export type SolarComparison = { model_id: string, scientific_status: string, profile_sha256: string,
  reference: SolarOutput, scenario: SolarOutput, delta_ac_kw: number, delta_ac_percent: number | null,
  energy_kwh: null, delta_definition: 'scenario_minus_reference' }

const object = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value)
const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)
const status = 'UNVALIDATED_PHYSICS_CANDIDATE'
const invalid = () => new InstallationReadError('invalid_response', 200)
const base = (site: string) => `/api/v1/installations/${encodeURIComponent(site)}/simulation/solar`

export async function readSimulationProfile(site: string, signal: AbortSignal): Promise<SimulationProfile> {
  const value = await readJson(base(site) + '/profile', signal)
  if (!object(value) || typeof value.profile_id !== 'string' || typeof value.profile_sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(value.profile_sha256)
    || value.scientific_status !== status || typeof value.pvlib_version !== 'string' || !object(value.parameters) || !object(value.hardware)
    || !object(value.parameter_provenance) || !object(value.review) || value.review.field_validated !== false
    || value.review.status !== 'CONSISTENT_WITH_DECLARED_SOURCES' || !Array.isArray(value.limitations) || !value.limitations.every(v => typeof v === 'string')
    || !Object.values(value.parameters).every(finite)
    || !finite(value.hardware.module_count) || !finite(value.hardware.inverter_count)) throw invalid()
  return value as SimulationProfile
}

function output(value: unknown, inputs: SolarConditions): value is SolarOutput {
  if (!object(value) || !object(value.inputs)) return false
  const actual = value.inputs
  return Object.entries(inputs).every(([key, number]) => actual[key] === number)
    && ['ac_power_kw', 'dc_power_kw', 'dc_after_losses_kw', 'estimated_cell_temperature_c', 'ac_limit_kw'].every(key => finite(value[key]))
    && (value.ac_power_kw as number) >= 0 && (value.ac_power_kw as number) <= (value.ac_limit_kw as number) + 1e-6
    && typeof value.inverter_clipped === 'boolean'
}

export async function compareSolar(site: string, profile: SimulationProfile, reference: SolarConditions, scenario: SolarConditions,
  acceptExperimental: boolean, signal: AbortSignal): Promise<SolarComparison> {
  const token = await csrf(signal)
  let response: Response
  try { response = await fetch(base(site), { method: 'POST', credentials: 'same-origin', cache: 'no-store', signal,
    headers: { 'Content-Type': 'application/json', [token.headerName]: token.token },
    body: JSON.stringify({ reference, scenario, profileSha256: profile.profile_sha256, acceptExperimental }) }) }
  catch (cause) { if (signal.aborted) throw cause; throw new InstallationReadError('network') }
  if (response.status === 401) throw new InstallationReadError('unauthenticated', 401)
  if (response.status === 403) throw new InstallationReadError('forbidden', 403)
  const value: unknown = await response.json().catch(() => null)
  if (!response.ok) throw new InstallationReadError('server', response.status, object(value) && typeof value.code === 'string' ? value.code : undefined)
  if (!object(value) || value.scientific_status !== status || value.profile_sha256 !== profile.profile_sha256
    || value.model_id !== 'siip-pvwatts-noct-aggregate-v1' || value.delta_definition !== 'scenario_minus_reference'
    || !output(value.reference, reference) || !output(value.scenario, scenario) || !finite(value.delta_ac_kw)
    || !(value.delta_ac_percent === null || finite(value.delta_ac_percent)) || value.energy_kwh !== null
    || Math.abs(value.delta_ac_kw - (value.scenario.ac_power_kw - value.reference.ac_power_kw)) > 1e-6) throw invalid()
  return value as SolarComparison
}
