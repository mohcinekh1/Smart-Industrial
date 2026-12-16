import { useEffect, useRef, useState } from 'react'
import { ArrowDownToLine, ArrowLeft, ArrowRight, CheckCircle2, Clock3, FileSearch, History, RefreshCw, ShieldAlert, X } from 'lucide-react'
import { Link } from 'react-router'
import { Badge, type Tone } from '../../components/ui/Badge'
import { useInstallation } from '../../app/InstallationContext'
import { InstallationReadError } from '../../services/installations'
import { analysisLabels, statusLabels, HISTORY_SAVED, isRecord, readAnalysisPage, readAnalysisDetail, type AnalysisDetail, type AnalysisEntry, type AnalysisPage, type AnalysisStamp, type AnalysisStatus, type AnalysisTask } from '../../services/analysis-history'
import { downloadAnalysis } from '../../services/solar-models'
import './analysis-history.css'
import { AlertFromAnalysis } from '../alerts/AlertFromAnalysis'

export const HISTORY_OPEN = 'siip:diagnostic-history-open'
const executionTime = (at: string) => new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'medium', timeZone: 'UTC' }).format(Date.parse(at))
const dataTime = (at: string, task: AnalysisTask) => new Intl.DateTimeFormat('fr-FR', { dateStyle: 'short', timeStyle: 'short', timeZone: task === 'CLASSIFICATION' ? 'Indian/Reunion' : 'America/Los_Angeles' }).format(Date.parse(at))
const number = (v: unknown, unit = '') => typeof v === 'number' && Number.isFinite(v) ? `${new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 2 }).format(v)}${unit ? ` ${unit}` : ''}` : '—'
const tone: Record<AnalysisStatus, Tone> = { SUCCEEDED: 'green', ABSTAINED: 'amber', FAILED: 'red' }
const reasonLabels: Record<string, string> = {
  AI_UNAVAILABLE: 'Le service IA était indisponible ou occupé.', AI_INVALID_RESPONSE: 'La réponse IA ne respectait pas le contrat attendu.',
  qualite_de_fenetre: 'La qualité de cette minute ne permettait pas de proposer une classe.',
  MISSING_WINDOW: 'Les quatre intervalles nécessaires ne sont pas disponibles.', MISSING_MEASUREMENTS: 'Une ou plusieurs mesures nécessaires manquent.',
  LOW_IRRADIANCE: 'L’éclairement est inférieur au régime étudié.', low_irradiance: 'L’éclairement est inférieur au régime étudié.',
  OUTSIDE_TRAINING_RANGE: 'Les conditions sortent des plages étudiées à l’apprentissage.',
  OUTSIDE_TRAINING_WEATHER_RANGE: 'Les conditions météo sortent des plages étudiées à l’apprentissage.',
}
function failure(error: unknown) {
  if (error instanceof InstallationReadError) {
    if (error.kind === 'unauthenticated') return 'Votre session a expiré. Reconnectez-vous pour consulter l’historique.'
    if (error.kind === 'forbidden') return 'Vous n’avez plus accès à l’historique de cette installation.'
    if (error.status === 404) return 'Cette analyse n’est pas disponible dans cette installation.'
    if (error.status === 400) return 'Vérifiez les filtres et les dates d’exécution.'
  }
  return 'L’historique est indisponible. Réessayez lorsque la connexion au serveur est rétablie.'
}
function noAccess(error: unknown) { return error instanceof InstallationReadError && ['unauthenticated', 'forbidden'].includes(error.kind) }
function sourceLabel(e: AnalysisEntry) { return e.inputScope === 'PV_REUNION_EXPERIMENT' ? 'PV Réunion · expérience distincte' : 'PVDAQ 2107 · mesures du site' }
function verdict(e: AnalysisEntry) {
  if (e.status === 'FAILED') return 'Calcul interrompu'
  if (e.status === 'ABSTAINED') return 'Aucune conclusion'
  if (e.task === 'FORECAST') return number(e.preview.forecast_kw, 'kW prévus')
  if (e.task === 'CLASSIFICATION') return isRecord(e.preview.prediction) && e.preview.prediction.classe === 'ombrage' ? 'Hypothèse d’ombrage' : 'Classe normale'
  return e.preview.isAnomaly === true ? 'Sous-performance à examiner' : 'Aucun signal sur la fenêtre'
}

export function SavedAnalysis({ value }: { value: AnalysisStamp }) {
  const { installation } = useInstallation()
  return <div className="analysis-saved" role="status"><CheckCircle2 size={19} /><span><strong>{value.archivedReplay ? 'Analyse archivée retrouvée' : 'Analyse enregistrée'}</strong><small>{executionTime(value.recordedAt)} UTC · réf. {value.analysisId.slice(0, 8)}</small></span>
    <button type="button" className="text-button" onClick={() => window.dispatchEvent(new CustomEvent(HISTORY_OPEN, { detail: { site: installation?.id, id: value.analysisId } }))}>Voir l’archive <ArrowRight size={15} /></button></div>
}

export function AnalysisHistory({ site, initialId = null }: { site: string, initialId?: string | null }) {
  const [task, setTask] = useState(''), [status, setStatus] = useState(''), [from, setFrom] = useState(''), [to, setTo] = useState('')
  const [cursors, setCursors] = useState<(string | undefined)[]>([undefined]), [refresh, setRefresh] = useState(0)
  const [page, setPage] = useState<AnalysisPage | null>(null), [busy, setBusy] = useState(true), [error, setError] = useState('')
  const [selected, setSelected] = useState<string | null>(initialId)
  const cursor = cursors.at(-1)
  function reset() { setCursors([undefined]) }
  function reload() { reset(); setRefresh(v => v + 1) }
  useEffect(() => {
    const callback = (event: Event) => { const detail = (event as CustomEvent<unknown>).detail; if (isRecord(detail) && detail.site === site) reload() }
    window.addEventListener(HISTORY_SAVED, callback)
    return () => window.removeEventListener(HISTORY_SAVED, callback)
  }, [site])
  useEffect(() => {
    const controller = new AbortController(); setBusy(true); setError(''); setPage(null)
    if (from && to && to < from) { setBusy(false); setError('La date de fin doit suivre la date de début.'); return () => controller.abort() }
    const end = to ? new Date(Date.parse(`${to}T00:00:00Z`) + 86400000).toISOString() : undefined
    readAnalysisPage(site, { task: task as AnalysisTask || undefined, status: status as AnalysisStatus || undefined,
      from: from ? `${from}T00:00:00Z` : undefined, to: end, cursor }, controller.signal)
      .then(value => { if (!controller.signal.aborted) setPage(value) })
      .catch(cause => { if (!controller.signal.aborted) { setError(failure(cause)); if (noAccess(cause)) setSelected(null) } })
      .finally(() => { if (!controller.signal.aborted) setBusy(false) })
    return () => controller.abort()
  }, [site, task, status, from, to, cursor, refresh])
  function denied(cause: unknown) { setSelected(null); setPage(null); setError(failure(cause)) }
  return <section className="panel analysis-history" aria-labelledby="history-title">
    <div className="analysis-history-heading"><div><span className="model-eyebrow">SUIVI DES EXÉCUTIONS</span><h2 id="history-title"><History size={23} /> Historique des analyses</h2><p>Retrouvez les résultats conservés, leurs données d’entrée et leur version de modèle.</p></div>
      <button type="button" className="button analysis-refresh" disabled={busy} onClick={reload}><RefreshCw size={17} /> Actualiser</button></div>
    <div className="analysis-history-note"><Clock3 size={18} /><p><strong>Exécution et observation sont deux dates différentes.</strong> Les filtres portent sur la date d’exécution en UTC. Les mesures restent historiques ; leur fenêtre est affichée dans l’heure du site étudié.</p></div>
    {page && <div className="analysis-counts" aria-label="Bilan des analyses filtrées">{([['total', 'Analyses enregistrées'], ['succeeded', 'Calculées'], ['abstained', 'Abstentions'], ['failed', 'Échecs techniques']] as const).map(([key, label]) => <div key={key}><strong>{page.counts[key]}</strong><span>{label}</span></div>)}</div>}
    <div className="analysis-filters"><label>Modèle<select value={task} onChange={e => { setTask(e.target.value); reset() }}><option value="">Tous les modèles</option>{Object.entries(analysisLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Statut<select value={status} onChange={e => { setStatus(e.target.value); reset() }}><option value="">Tous les statuts</option>{Object.entries(statusLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Exécutée du · UTC<input type="date" value={from} onChange={e => { setFrom(e.target.value); reset() }} /></label><label>Au · UTC, inclus<input type="date" value={to} onChange={e => { setTo(e.target.value); reset() }} /></label>
      <button type="button" className="text-button" onClick={() => { setTask(''); setStatus(''); setFrom(''); setTo(''); reset() }}>Réinitialiser</button></div>
    {busy && <div className="analysis-empty" role="status"><RefreshCw size={26} /><p>Lecture de l’historique enregistré…</p></div>}
    {error && <div className="diagnostic-error" role="alert"><p>{error}</p><button type="button" className="text-button" onClick={reload}>Réessayer</button><Link to="/connexion">Vérifier la connexion</Link></div>}
    {!busy && !error && page?.items.length === 0 && <div className="analysis-empty"><FileSearch size={34} /><h3>Aucune analyse pour ces critères</h3><p>Lancez une analyse depuis « Nouvelle analyse » pour la retrouver dans cet historique.</p></div>}
    {!!page?.items.length && <><div className="analysis-table-wrap"><table className="analysis-table"><caption className="sr-only">Analyses archivées de l’installation autorisée</caption><thead><tr><th>Exécution · UTC</th><th>Modèle et source</th><th>Fenêtre observée · heure du site</th><th>Résultat</th><th>Statut</th><th><span className="sr-only">Détail</span></th></tr></thead><tbody>{page.items.map(e => <tr key={e.id}><td><time dateTime={e.recordedAt}>{executionTime(e.recordedAt)}</time><small>{e.authorName}</small></td><td><strong>{analysisLabels[e.task]}</strong><small className={e.task === 'CLASSIFICATION' ? 'analysis-external' : ''}>{sourceLabel(e)}</small></td><td>{dataTime(e.dataStart, e.task)}<small>au {dataTime(e.dataEnd, e.task)} · {e.task === 'CLASSIFICATION' ? 'UTC+4' : 'UTC−7'}</small></td><td>{verdict(e)}</td><td><Badge tone={tone[e.status]}>{statusLabels[e.status]}</Badge></td><td><button type="button" className="text-button" onClick={() => setSelected(e.id)} aria-label={`Consulter ${analysisLabels[e.task]} du ${executionTime(e.recordedAt)} UTC`}>Consulter <ArrowRight size={15} /></button></td></tr>)}</tbody></table></div>
      <div className="analysis-pagination"><button type="button" disabled={cursors.length === 1 || busy} onClick={() => setCursors(v => v.slice(0, -1))}><ArrowLeft size={16} /> Précédent</button><span>Page {cursors.length} · {page.counts.total} analyse{page.counts.total !== 1 ? 's' : ''}</span><button type="button" disabled={!page.nextCursor || busy} onClick={() => { if (page.nextCursor) setCursors(v => [...v, page.nextCursor!]) }}>Suivant <ArrowRight size={16} /></button></div></>}
    <p className="analysis-history-footnote">Ces enregistrements décrivent des exécutions expérimentales. Une abstention ne prouve pas un fonctionnement normal ; un signalement ne confirme pas une panne.</p>
    {selected && <AnalysisDialog key={`${site}/${selected}`} site={site} id={selected} onClose={() => setSelected(null)} onDenied={denied} />}
  </section>
}

function AnalysisDialog({ site, id, onClose, onDenied }: { site: string, id: string, onClose: () => void, onDenied: (cause: unknown) => void }) {
  const dialog = useRef<HTMLDialogElement>(null), pending = useRef<AbortController | null>(null)
  const [detail, setDetail] = useState<AnalysisDetail | null>(null), [error, setError] = useState(''), [exporting, setExporting] = useState(false)
  useEffect(() => { const element = dialog.current; element?.showModal(); return () => element?.close() }, [])
  useEffect(() => { const controller = new AbortController(); pending.current = controller
    readAnalysisDetail(site, id, controller.signal).then(value => { if (!controller.signal.aborted) setDetail(value) })
      .catch(cause => { if (!controller.signal.aborted) { if (noAccess(cause)) onDenied(cause); else setError(failure(cause)) } })
    return () => controller.abort()
  }, [site, id])
  async function exportRecord() {
    setExporting(true); setError('')
    try { const value = await readAnalysisDetail(site, id, pending.current?.signal); downloadAnalysis(value, `diagnostic-${id}.json`) }
    catch (cause) { if (noAccess(cause)) onDenied(cause); else if (!pending.current?.signal.aborted) setError(failure(cause)) }
    finally { if (!pending.current?.signal.aborted) setExporting(false) }
  }
  const e = detail?.analysis, result = detail?.result
  return <dialog ref={dialog} className="analysis-dialog" aria-labelledby="analysis-detail-title" onCancel={onClose}><div className="analysis-dialog-top"><div><span className="model-eyebrow">ARCHIVE CONSERVÉE</span><h2 id="analysis-detail-title">Détail de l’analyse</h2></div><button type="button" className="analysis-close" onClick={onClose} aria-label="Fermer le détail" autoFocus><X /></button></div>
    {error && <p className="diagnostic-error" role="alert">{error}</p>}{!detail && !error && <p role="status">Lecture de l’analyse archivée…</p>}
    {detail && e && result && <><div className="analysis-detail-summary"><div><h3>{analysisLabels[e.task]}</h3><p>{sourceLabel(e)}</p></div><Badge tone={tone[e.status]}>{statusLabels[e.status]}</Badge></div>
      {e.task === 'CLASSIFICATION' && <div className="model-source-note"><ShieldAlert size={20} /><p>Expérience PV Réunion distincte. Ce résultat ne diagnostique pas l’installation PVDAQ sélectionnée.</p></div>}
      <dl className="analysis-metadata"><div><dt>Exécutée le</dt><dd>{executionTime(e.recordedAt)} UTC</dd></div><div><dt>Demandée par</dt><dd>{e.authorName}</dd></div><div><dt>Données observées</dt><dd>{dataTime(e.dataStart, e.task)} — {dataTime(e.dataEnd, e.task)} · {e.task === 'CLASSIFICATION' ? 'UTC+4' : 'UTC−7'}</dd></div><div><dt>Modèle utilisé</dt><dd>{e.modelId}</dd></div></dl>
      <div className={`analysis-archived-verdict ${e.status === 'FAILED' ? 'failed' : ''}`}><strong>{verdict(e)}</strong><p>{e.reason ? reasonLabels[e.reason] ?? `Analyse non concluante : ${e.reason}.` : 'Résultat expérimental conservé dans son périmètre d’étude. Il ne constitue pas une confirmation de panne.'}</p></div>
      {e.status === 'SUCCEEDED' && e.task === 'ANOMALY' && <div className="analysis-result-grid"><Value label="Puissance mesurée" value={number(result.observedPowerKw, 'kW')} /><Value label="Référence attendue" value={number(result.expectedPowerKw, 'kW')} /><Value label="Déficit moyen sur la fenêtre" value={number(typeof result.meanRelativePowerDeficit === 'number' ? result.meanRelativePowerDeficit * 100 : null, '%')} /></div>}
      {e.status === 'SUCCEEDED' && e.task === 'CLASSIFICATION' && isRecord(result.prediction) && <div className="analysis-result-grid"><Value label="Classe proposée" value={String(result.prediction.classe)} /><Value label="Score de classe" value={number(result.prediction.score)} /><Value label="Seuil de décision" value={number(result.score_threshold)} /></div>}
      {e.status === 'SUCCEEDED' && e.task === 'FORECAST' && <><div className="analysis-result-grid"><Value label="Puissance prévue" value={number(result.forecast_kw, 'kW')} /><Value label="Référence de persistance" value={number(result.persistence_kw, 'kW')} /><Value label="Énergie prévue sur 15 min" value={number(typeof result.forecast_kw === 'number' ? result.forecast_kw * .25 : null, 'kWh')} /></div><p className="analysis-target">Intervalle prévu : {typeof result.target_start_utc === 'string' && dataTime(result.target_start_utc, e.task)} — {typeof result.target_end_utc === 'string' && dataTime(result.target_end_utc, e.task)} · heure du site.</p></>}
      <InputSnapshot inputs={detail.inputs} task={e.task} />
      <AlertFromAnalysis key={e.id} detail={detail} site={site} />
      <details className="analysis-trace"><summary>Traçabilité et versions conservées</summary><dl><div><dt>Référence d’analyse</dt><dd>{e.id}</dd></div><div><dt>Jeu de données</dt><dd>{e.datasetReference}</dd></div><div><dt>Empreinte du modèle</dt><dd>{e.modelSha256 ?? 'Aucun artefact confirmé pour cette exécution'}</dd></div><div><dt>Empreinte des entrées archivées</dt><dd>{detail.inputSha256}</dd></div><div><dt>Empreinte du résultat archivé</dt><dd>{detail.resultSha256}</dd></div></dl></details>
      <div className="analysis-dialog-actions"><p>Archive consultée sans relancer le modèle.</p><button type="button" className="button button-primary" disabled={exporting} onClick={() => void exportRecord()}><ArrowDownToLine size={17} /> {exporting ? 'Vérification de l’accès…' : 'Exporter l’archive JSON'}</button></div></>}
  </dialog>
}
function Value({ label, value }: { label: string, value: string }) { return <div><span>{label}</span><strong>{value}</strong></div> }
function InputSnapshot({ inputs, task }: { inputs: Record<string, unknown>, task: AnalysisTask }) {
  const observations = Array.isArray(inputs.observations) ? inputs.observations.filter(isRecord) : []
  const fields: Record<string, string> = { ac_power_w: 'Puissance AC · W', dc_current_a: 'Courant DC · A', dc_voltage_v: 'Tension DC · V', ac_current_a: 'Courant AC · A', ac_voltage_v: 'Tension AC · V', gti_w_m2: 'Irradiance · W/m²', ambient_c: 'Température · °C' }
  const measurements = isRecord(inputs.measurements) ? inputs.measurements : null
  return <details className="analysis-inputs"><summary>Données d’entrée conservées</summary>{observations.length ? <div className="analysis-table-wrap"><table className="analysis-table"><thead><tr><th>Intervalle · heure du site</th><th>Puissance AC · kW</th><th>Irradiance · W/m²</th><th>Température · °C</th></tr></thead><tbody>{observations.map((row, i) => <tr key={i}><td>{typeof row.interval_start_utc === 'string' ? dataTime(row.interval_start_utc, task) : '—'}</td>{['ac_power_kw', 'poa_irradiance_w_m2', 'ambient_temperature_c'].map(key => <td key={key}>{row[key] === '' || row[key] == null ? 'Absente' : String(row[key])}</td>)}</tr>)}</tbody></table></div> : measurements ? <dl className="analysis-measurements">{Object.entries(fields).map(([key, label]) => <div key={key}><dt>{label}</dt><dd>{number(measurements[key])}</dd></div>)}</dl> : <p>Aucune entrée admissible complète n’a été conservée pour cette exécution. Aucune valeur manquante n’est remplacée par zéro.</p>}</details>
}
