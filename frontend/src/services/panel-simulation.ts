import { InstallationReadError, readJson } from './installations'
import { csrf } from './session'
import type { SolarConditions } from './solar-simulation'

export const panelIds = ['P1', 'P2', 'P3', 'P4', 'P5', 'P6', 'P7', 'P8', 'P9'] as const
export type PanelId = typeof panelIds[number]
export type PanelEffects = { shadedPanelId: PanelId | null, shadingPercent: number, disconnectedPanelId: PanelId | null }
export type PanelProfile = { model_id: string, physical_scope: string, profile_id: string, profile_sha256: string,
  scientific_status: string, field_validated: false, limitations: string[], provenance: Record<string, string> }
type StringOutput = { string_id: string, panel_ids: PanelId[], status: 'ACTIVE' | 'OPEN_CIRCUIT', current_a: number, voltage_v: number | null, dc_power_kw: number }
type PanelOutput = { panel_id: PanelId, string_id: string, string_open: boolean, disconnected: boolean, bypassed: boolean,
  effective_irradiance_w_m2: number, estimated_cell_temperature_c: number | null, current_a: number, voltage_v: number | null, dc_contribution_kw: number }
export type PanelResult = { inputs: SolarConditions, effects: { shaded_panel_id: PanelId | null, shading_percent: number, disconnected_panel_id: PanelId | null },
  ac_power_kw: number, dc_power_kw: number, dc_after_losses_kw: number, ac_limit_kw: number, strings: StringOutput[], panels: PanelOutput[] }
export type PanelComparison = { reference: PanelResult, scenario: PanelResult, delta_ac_kw: number, delta_ac_percent: number | null,
  profile_sha256: string, energy_kwh: null }

const scope = 'PEDAGOGICAL_NINE_PANEL_ARRAY_NOT_PVDAQ', model = 'siip-cec-panel-workshop-v1', status = 'UNVALIDATED_PHYSICS_CANDIDATE'
const object = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v)
const finite = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v)
const invalid = () => new InstallationReadError('invalid_response', 200)
const base = (site: string) => `/api/v1/installations/${encodeURIComponent(site)}/simulation/solar/panels`
function identity(v: unknown): v is Record<string, unknown> { return object(v) && v.model_id === model && v.physical_scope === scope && v.scientific_status === status }

export async function readPanelProfile(site: string, signal: AbortSignal): Promise<PanelProfile> {
  const v = await readJson(base(site) + '/profile', signal)
  if (!identity(v) || v.field_validated !== false || typeof v.profile_sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(v.profile_sha256)
    || typeof v.profile_id !== 'string' || !object(v.provenance) || !Object.values(v.provenance).every(s => typeof s === 'string')
    || !Array.isArray(v.limitations) || !v.limitations.every(s => typeof s === 'string')) throw invalid()
  return v as PanelProfile
}

function output(v: unknown, weather: SolarConditions): v is PanelResult {
  if (!object(v) || !object(v.inputs) || !object(v.effects)) return false
  const inputs = v.inputs
  if (!Object.entries(weather).every(([k, n]) => inputs[k] === n) || !['ac_power_kw', 'dc_power_kw', 'dc_after_losses_kw'].every(k => finite(v[k]) && v[k] >= 0)
    || v.ac_limit_kw !== 3 || (v.ac_power_kw as number) > (v.dc_after_losses_kw as number) + 1e-6 || (v.ac_power_kw as number) > 3 + 1e-6
    || (v.dc_after_losses_kw as number) > (v.dc_power_kw as number) + 1e-6 || !Array.isArray(v.strings) || v.strings.length !== 3 || !Array.isArray(v.panels) || v.panels.length !== 9) return false
  if (!v.strings.every((s, i) => object(s) && s.string_id === `S${i + 1}` && Array.isArray(s.panel_ids) && s.panel_ids.join(',') === panelIds.slice(i * 3, i * 3 + 3).join(',')
    && ['ACTIVE', 'OPEN_CIRCUIT'].includes(String(s.status)) && finite(s.dc_power_kw) && s.dc_power_kw >= 0 && finite(s.current_a) && s.current_a >= 0
    && (s.status === 'OPEN_CIRCUIT' ? s.dc_power_kw === 0 && s.current_a === 0 && s.voltage_v === null : finite(s.voltage_v)))) return false
  if (!v.panels.every((p, i) => object(p) && p.panel_id === panelIds[i] && p.string_id === `S${Math.floor(i / 3) + 1}`
    && ['string_open', 'disconnected', 'bypassed'].every(k => typeof p[k] === 'boolean') && finite(p.dc_contribution_kw) && finite(p.current_a) && finite(p.effective_irradiance_w_m2)
    && (p.string_open ? p.voltage_v === null && p.estimated_cell_temperature_c === null : finite(p.voltage_v) && finite(p.estimated_cell_temperature_c)))) return false
  const strings = v.strings as StringOutput[], panels = v.panels as PanelOutput[]
  return Math.abs(strings.reduce((n, s) => n + s.dc_power_kw, 0) - (v.dc_power_kw as number)) < 1e-6
    && Math.abs(panels.reduce((n, p) => n + p.dc_contribution_kw, 0) - (v.dc_power_kw as number)) < 1e-6
}

export async function comparePanels(site: string, profile: PanelProfile, weather: SolarConditions, effects: PanelEffects, signal: AbortSignal): Promise<PanelComparison> {
  const token = await csrf(signal)
  let response: Response
  try { response = await fetch(base(site), { method: 'POST', credentials: 'same-origin', cache: 'no-store', signal,
    headers: { 'Content-Type': 'application/json', [token.headerName]: token.token },
    body: JSON.stringify({ weather, ...effects, acceptExperimental: true, profileSha256: profile.profile_sha256 }) }) }
  catch (cause) { if (signal.aborted) throw cause; throw new InstallationReadError('network') }
  if (response.status === 401) throw new InstallationReadError('unauthenticated', 401)
  if (response.status === 403) throw new InstallationReadError('forbidden', 403)
  const v: unknown = await response.json().catch(() => null)
  if (!response.ok) throw new InstallationReadError('server', response.status, object(v) && typeof v.code === 'string' ? v.code : undefined)
  if (!identity(v) || v.profile_sha256 !== profile.profile_sha256 || !output(v.reference, weather) || !output(v.scenario, weather)
    || v.delta_definition !== 'scenario_minus_reference' || !finite(v.delta_ac_kw) || v.energy_kwh !== null
    || Math.abs(v.delta_ac_kw - (v.scenario.ac_power_kw - v.reference.ac_power_kw)) > 1e-6
    || (v.reference.ac_power_kw === 0 ? v.delta_ac_percent !== null : !finite(v.delta_ac_percent) || Math.abs(v.delta_ac_percent - v.delta_ac_kw / v.reference.ac_power_kw * 100) > 1e-6)
    || v.scenario.effects.shaded_panel_id !== effects.shadedPanelId || v.scenario.effects.shading_percent !== effects.shadingPercent || v.scenario.effects.disconnected_panel_id !== effects.disconnectedPanelId) throw invalid()
  return v as unknown as PanelComparison
}
