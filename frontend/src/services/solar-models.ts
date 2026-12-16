import { readJson, InstallationReadError } from './installations.ts'
import { csrf } from './session.ts'
import { recordedStamp, notifyRecorded, type AnalysisStamp } from './analysis-history.ts'

export type CurvePoint = { at: string, day: string, observed: number, expected?: number, forecast?: number, persistence?: number, flag?: boolean }
export type ForecastMetrics = { n: number, mae_kw: number, rmse_kw: number, bias_kw: number }
export type ClassificationMetrics = { balanced_accuracy_by_group: number, confusion_matrix_rows_actual_columns_predicted: number[][],
  false_shading_flags: number, by_window: Record<string, { support: number, precision: number, recall: number, f1: number }> }
export type SolarEvidence = { schema_version: 1, scope: string,
  anomaly: { model_id: string, series: CurvePoint[], report: { scored_windows: number, isolation_forest_flags: number, rule_flags: number,
    common_flags: number, reference_metrics_same_observations: Record<string, { n: number, mae_kw: number, bias_kw_expected_minus_observed: number }> } },
  classification: { model_id: string, model_sha256: string, dataset_sha256: string,
    cases: { minute: string, status: string, power_w: number | null, label: number | null }[],
    report: { minutes_with_electrical_data: number, scored_fraction: number, results_by_status: Record<string, number>,
      methods: Record<string, ClassificationMetrics>, all_applicable_targets_met: boolean, gain_over_rule: number } },
  forecast: { model_id: string, model_sha256: string, series: CurvePoint[], report: { selected: string,
    validation: Record<string, ForecastMetrics>, evaluation: Record<string, ForecastMetrics>, evaluated: number,
    evaluation_candidates: number, out_of_training_range: number, improvement_over_persistence_pct: number,
    empirical_evaluation_band_coverage: number, empirical_validation_error_q90_kw: number } } }
export type ClassificationResult = { model_id: string, model_sha256: string, scope: string, minute: string, truth_label: string | null,
  source_quality: string, prediction: { classe: 'normal' | 'ombrage' | 'indéterminé', score?: number, motif?: string },
  measurements: Record<string, number | null>, score_threshold: number, baseline_flag: boolean | null,
  decision_path: { feature: string, value: number, threshold: number, operator: string }[], correlation_id: string } & AnalysisStamp
export type ForecastResult = { model_id: string, status: 'FORECASTED' | 'ABSTAINED', reason?: string, model_sha256?: string,
  issued_at_utc?: string, target_start_utc?: string, target_end_utc?: string, forecast_kw?: number, persistence_kw?: number,
  empirical_lower_kw?: number, empirical_upper_kw?: number, correlation_id?: string } & AnalysisStamp
function record(v: unknown): v is Record<string, unknown> { return typeof v === 'object' && v !== null && !Array.isArray(v) }
const bad = () => new InstallationReadError('invalid_response', 200)
const hash = (v: unknown) => typeof v === 'string' && /^[a-f0-9]{64}$/.test(v)
function safeNumbers(v: unknown): boolean { return typeof v === 'number' ? Number.isFinite(v) : Array.isArray(v) ? v.every(safeNumbers) : record(v) ? Object.values(v).every(safeNumbers) : true }
export function parseEvidence(value: unknown): SolarEvidence {
  if (!record(value) || value.schema_version !== 1 || value.scope !== 'HISTORICAL_SOLAR_LABORATORY_NOT_SELECTED_INSTALLATION'
    || !record(value.anomaly) || value.anomaly.model_id !== 'pvdaq2107-model1-v2' || !Array.isArray(value.anomaly.series)
    || !record(value.anomaly.report) || !record(value.anomaly.report.reference_metrics_same_observations)
    || !record(value.classification) || value.classification.model_id !== 'model2_pv_reunion_v1'
    || !hash(value.classification.model_sha256) || !Array.isArray(value.classification.cases) || value.classification.cases.length === 0 || value.classification.cases.length > 4000
    || !record(value.classification.report) || !record(value.classification.report.methods)
    || !record(value.forecast) || value.forecast.model_id !== 'pvdaq2107-forecast-v1' || !hash(value.forecast.model_sha256)
    || !Array.isArray(value.forecast.series) || !record(value.forecast.report) || !record(value.forecast.report.evaluation) || !safeNumbers(value)) throw bad()
  for (const group of [value.anomaly.series, value.forecast.series]) {
    if (group.length > 200 || !group.every(p => record(p) && typeof p.at === 'string' && Number.isFinite(Date.parse(p.at)) && typeof p.observed === 'number')) throw bad()
  }
  if (!value.classification.cases.every(c => record(c) && typeof c.minute === 'string' && /^2022-\d\d-\d\dT\d\d:\d\d:00\+04:00$/.test(c.minute)
    && typeof c.status === 'string' && (c.power_w === null || typeof c.power_w === 'number') && [null, 0, 1].includes(c.label as null | number))) throw bad()
  const forecastReport = value.forecast.report, classificationReport = value.classification.report
  const evaluation = forecastReport.evaluation, classificationMethods = classificationReport.methods
  if (!record(evaluation) || !record(forecastReport.validation) || typeof forecastReport.selected !== 'string' || !record(evaluation[forecastReport.selected])
    || !record(value.anomaly.report.reference_metrics_same_observations.weather_calendar_median)) throw bad()
  for (const metrics of Object.values(evaluation)) {
    if (!record(metrics) || !['n', 'mae_kw', 'rmse_kw', 'bias_kw'].every(k => typeof metrics[k] === 'number')) throw bad()
  }
  if (!record(classificationMethods) || !record(classificationMethods.arbre) || !Array.isArray(classificationMethods.arbre.confusion_matrix_rows_actual_columns_predicted)
    || classificationMethods.arbre.confusion_matrix_rows_actual_columns_predicted.length !== 2
    || !classificationMethods.arbre.confusion_matrix_rows_actual_columns_predicted.every(row => Array.isArray(row) && row.length === 2 && row.every(n => Number.isInteger(n) && n >= 0))) throw bad()
  return value as SolarEvidence
}
export async function readSolarEvidence(site: string, signal?: AbortSignal) {
  return parseEvidence(await readJson(`/api/v1/installations/${encodeURIComponent(site)}/diagnostics/pv/laboratory`, signal))
}
async function post(site: string, action: string, body: object, signal?: AbortSignal): Promise<unknown> {
  const token = await csrf(signal)
  let response: Response
  try { response = await fetch(`/api/v1/installations/${encodeURIComponent(site)}/diagnostics/pv/${action}`, {
    method: 'POST', credentials: 'same-origin', cache: 'no-store', signal,
    headers: { 'Content-Type': 'application/json', [token.headerName]: token.token, 'Idempotency-Key': crypto.randomUUID() }, body: JSON.stringify(body),
  }) } catch (e) { if (signal?.aborted || (e instanceof Error && e.name === 'AbortError')) throw e; throw new InstallationReadError('network') }
  if (response.status === 401) throw new InstallationReadError('unauthenticated', 401)
  if (response.status === 403) throw new InstallationReadError('forbidden', 403)
  let value: unknown
  try { value = await response.json() } catch { if (!response.ok) throw new InstallationReadError('server', response.status); throw bad() }
  notifyRecorded(site, value)
  if (!response.ok) throw new InstallationReadError('server', response.status, record(value) && typeof value.code === 'string' ? value.code : undefined)
  return value
}
export async function classifySolarMinute(site: string, minute: string, modelHash: string, signal?: AbortSignal): Promise<ClassificationResult> {
  const result = await post(site, 'classification', { minute }, signal)
  if (!record(result) || result.model_id !== 'model2_pv_reunion_v1' || result.model_sha256 !== modelHash
    || result.scope !== 'PV_REUNION_INVERTER_1_EXPERIMENT_ONLY' || result.minute !== minute
    || !record(result.prediction) || !['normal', 'ombrage', 'indéterminé'].includes(String(result.prediction.classe))
    || !Array.isArray(result.decision_path) || !record(result.measurements) || !safeNumbers(result)) throw bad()
  if (result.prediction.classe !== 'indéterminé' && (typeof result.prediction.score !== 'number' || result.prediction.score < 0 || result.prediction.score > 1
    || typeof result.score_threshold !== 'number' || result.score_threshold < 0 || result.score_threshold > 1
    || !result.decision_path.every(step => record(step) && typeof step.feature === 'string' && typeof step.value === 'number' && typeof step.threshold === 'number' && ['<=', '>'].includes(String(step.operator))))) throw bad()
  if (recordedStamp(result).historyStatus !== (result.prediction.classe === 'indéterminé' ? 'ABSTAINED' : 'SUCCEEDED')) throw bad()
  return result as ClassificationResult
}
export async function forecastSolarWindow(site: string, sourceId: string, windowLastInterval: string, modelHash: string, signal?: AbortSignal): Promise<ForecastResult> {
  const result = await post(site, 'forecast', { sourceId, windowLastInterval }, signal)
  if (!record(result) || result.model_id !== 'pvdaq2107-forecast-v1' || !safeNumbers(result)) throw bad()
  if (result.status === 'FORECASTED') {
    if (result.model_sha256 !== modelHash || typeof result.target_start_utc !== 'string' || typeof result.target_end_utc !== 'string'
      || Date.parse(result.target_start_utc) !== Date.parse(windowLastInterval) + 900000
      || Date.parse(result.target_end_utc) !== Date.parse(windowLastInterval) + 1800000
      || !['forecast_kw', 'persistence_kw', 'empirical_lower_kw', 'empirical_upper_kw'].every(k => typeof result[k] === 'number' && (result[k] as number) >= 0)) throw bad()
    if ((result.empirical_lower_kw as number) > (result.forecast_kw as number) || (result.empirical_upper_kw as number) < (result.forecast_kw as number)) throw bad()
  } else if (result.status !== 'ABSTAINED' || typeof result.reason !== 'string') throw bad()
  if (recordedStamp(result).historyStatus !== (result.status === 'ABSTAINED' ? 'ABSTAINED' : 'SUCCEEDED')) throw bad()
  return result as ForecastResult
}

export function downloadAnalysis(value: object, name: string) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: 'application/json' }))
  const link = document.createElement('a'); link.href = url; link.download = name; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000)
}
