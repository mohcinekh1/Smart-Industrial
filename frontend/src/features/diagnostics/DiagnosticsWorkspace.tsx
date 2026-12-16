import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Activity, ArrowRight, Database, LoaderCircle, RefreshCw, ShieldAlert, Zap } from 'lucide-react'
import { Link } from 'react-router'
import { useInstallation } from '../../app/InstallationContext'
import { analyzePvWindow, readDiagnosticContext, type DiagnosticContext, type DiagnosticResult } from '../../services/diagnostics'
import { InstallationReadError } from '../../services/installations'
import { SessionError } from '../../services/session'
import { Badge } from '../../components/ui/Badge'
import { MetricCard } from '../dashboard/MetricCard'
import { formatDate } from '../../shared/format'
import { downloadAnalysis } from '../../services/solar-models'
import { SavedAnalysis } from './AnalysisHistory'

const time = new Intl.DateTimeFormat('fr-FR', { hour: '2-digit', minute: '2-digit', timeZone: 'America/Los_Angeles' })
const scoreNumber = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 3, maximumFractionDigits: 4 })
const reasons: Record<string, string> = {
  MISSING_MEASUREMENTS: 'Une ou plusieurs mesures nécessaires manquent. Aucune valeur n’a été remplacée par zéro.',
  MISSING_WINDOW: 'Quatre quarts d’heure consécutifs ne sont pas disponibles pour cette fenêtre.',
  HISTORY_NOT_READY: 'L’historique admissible est trop court : quatre quarts d’heure consécutifs sont nécessaires.',
  LOW_IRRADIANCE: 'L’irradiance est inférieure au seuil de fonctionnement étudié pour ce modèle (100 W/m²).',
  OUTSIDE_TRAINING_WEATHER_RANGE: 'Les conditions météo sortent des plages observées pendant l’apprentissage.',
  INVALID_MEASUREMENT_CONTRACT: 'Les mesures ou leurs horodatages ne respectent pas le contrat du modèle.',
  NON_POSITIVE_EXPECTED_POWER: 'La puissance attendue ne permet pas de calculer un déficit fiable.',
  OUTSIDE_DEVELOPMENT_PERIOD: 'Cette période ne fait pas partie du périmètre de développement de ce candidat.',
  NEGATIVE_POWER: 'Cette mesure de puissance négative ne peut pas être analysée par ce pilote.',
  PROVENANCE_MISMATCH: 'Les mesures stockées ne correspondent pas aux observations sources conservées.',
  INACTIVE_SENSOR: 'Un capteur nécessaire est inactif dans le référentiel.',
}
function failure(error: unknown) {
  if (error instanceof InstallationReadError && error.code === 'ANALYSIS_STORAGE_UNAVAILABLE') return 'L’enregistrement n’a pas pu être confirmé. Vérifiez l’historique avant de relancer une analyse.'
  if (error instanceof InstallationReadError && ['AI_UNAVAILABLE', 'AI_INVALID_RESPONSE'].includes(error.code ?? '')) return 'Le calcul a échoué. L’échec est enregistré et consultable dans l’historique des analyses.'
  if ((error instanceof InstallationReadError || error instanceof SessionError) && error.kind === 'unauthenticated') return 'Votre session a expiré. Reconnectez-vous pour analyser les mesures.'
  if ((error instanceof InstallationReadError || error instanceof SessionError) && error.kind === 'forbidden') return 'Accès refusé à cette installation ou session à renouveler.'
  if (error instanceof InstallationReadError && error.status === 503) return 'Le service IA est indisponible ou occupé. Réessayez dans un instant.'
  if (error instanceof InstallationReadError && error.kind === 'invalid_response') return 'Le résultat reçu est incompatible. Aucune conclusion IA ne peut être affichée.'
  return 'L’analyse est indisponible. Vérifiez la connexion aux services puis réessayez.'
}
function windowLabel(at: string) {
  const last = Date.parse(at)
  return `${time.format(last - 45 * 60000)} – ${time.format(last + 15 * 60000)}`
}

function AnalysisResult({ result }: { result: DiagnosticResult }) {
  if (result.status === 'ABSTAINED') return <div className="diagnostic-abstention" role="status">
    <ShieldAlert size={25} /><div><h3>Analyse non réalisable sur cette fenêtre</h3>
      <p>{reasons[result.reason ?? ''] ?? 'La qualité ou le contexte des données ne permet pas de produire un résultat.'}</p>
      <small>Ce résultat ne signifie pas que l’installation fonctionne normalement.</small></div></div>
  return <div className="diagnostic-output" aria-live="polite">
    <div className={`diagnostic-conclusion ${result.isAnomaly ? 'review' : ''}`} role="status">
      <Activity size={23} /><div><h3>{result.isAnomaly ? 'Sous-performance à examiner' : 'Aucun signal de sous-performance sur cette fenêtre'}</h3>
        <p>Résultat expérimental sur des observations historiques. Une panne ne peut pas être confirmée par ce signal seul.</p></div>
      <Badge tone={result.isAnomaly ? 'amber' : 'green'}>{result.isAnomaly ? 'À examiner' : 'Pas de signal'}</Badge>
    </div>
    <div className="diagnostic-metrics">
      <MetricCard label="Puissance AC mesurée" value={result.observedPowerKw} unit="kW" note="Dernier quart d’heure de la fenêtre" icon={Zap} />
      <MetricCard label="Puissance attendue" value={result.expectedPowerKw} unit="kW" note="Référence empirique du modèle v2" icon={Activity} teal />
      <MetricCard label="Déficit moyen sur une heure" value={result.meanRelativePowerDeficit === null ? null : result.meanRelativePowerDeficit * 100} unit="%" note="Un déficit négatif indique une production supérieure à la référence" icon={ShieldAlert} />
    </div>
    <p className="diagnostic-baseline">Règle simple de comparaison : <strong>{result.baselineFlag ? 'signalement sur cette fenêtre' : 'aucun signalement sur cette fenêtre'}</strong>.</p>
    <div className="model-score"><div><span>Score statistique</span><strong>{scoreNumber.format(result.score!)} <small>/ seuil {scoreNumber.format(result.scoreThreshold!)}</small></strong></div><meter min={0} max={1} value={result.score!} aria-label="Score Isolation Forest" /><p>Un signal exige le dépassement du seuil et un déficit positif. Ce score n’est pas une probabilité de panne.</p></div>
    <button type="button" className="text-button model-download" onClick={() => downloadAnalysis(result, 'analyse-modele-1.json')}>Exporter l’analyse JSON</button>
    <details className="diagnostic-trace"><summary>Indicateurs et traçabilité de l’analyse</summary><dl>
      <div><dt>Fenêtre, heure du site</dt><dd>{time.format(Date.parse(result.windowStartUtc))} – {time.format(Date.parse(result.windowEndExclusiveUtc))}</dd></div>
      <div><dt>Score / seuil</dt><dd>{result.score === null ? '—' : scoreNumber.format(result.score)} / {result.scoreThreshold === null ? '—' : scoreNumber.format(result.scoreThreshold)} — score statistique, pas une probabilité de panne</dd></div>
      <div><dt>Modèle</dt><dd>{result.modelId}</dd></div>
      <div><dt>Identifiant d’analyse</dt><dd>{result.correlationId}</dd></div>
      <div><dt>Empreinte du modèle</dt><dd>{result.modelSha256}</dd></div>
    </dl></details>
  </div>
}

function Workspace({ siteId, name }: { siteId: string, name: string }) {
  const [context, setContext] = useState<DiagnosticContext | null>(null)
  const [day, setDay] = useState('')
  const [at, setAt] = useState('')
  const [result, setResult] = useState<DiagnosticResult | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const analysis = useRef<AbortController | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    readDiagnosticContext(siteId, controller.signal).then(value => {
      if (controller.signal.aborted) return
      setContext(value)
      const selected = value.recommendedWindowLastInterval ?? value.intervals[0]?.lastIntervalUtc ?? ''
      setAt(selected); setDay(value.intervals.find(i => i.lastIntervalUtc === selected)?.localDay ?? '')
    }).catch((cause: unknown) => { if (!controller.signal.aborted) setError(failure(cause)) })
    return () => { controller.abort(); analysis.current?.abort() }
  }, [siteId, attempt])
  function resetResult() { analysis.current?.abort(); setBusy(false); setResult(null); setError('') }
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!context?.sourceId || !at || busy) return
    const controller = new AbortController(); analysis.current?.abort(); analysis.current = controller
    setBusy(true); setError(''); setResult(null)
    try {
      const response = await analyzePvWindow(siteId, context.sourceId, at, controller.signal)
      if (!controller.signal.aborted) setResult(response)
    } catch (cause) { if (!controller.signal.aborted) setError(failure(cause)) }
    finally { if (!controller.signal.aborted) setBusy(false) }
  }
  const days = context ? [...new Set(context.intervals.map(i => i.localDay))] : []
  return <div className="diagnostic-workspace">
    <div className="diagnostic-site"><Database size={18} /><span><strong>{name}</strong><small>Source publique historique · extrait de développement de septembre 2024</small></span><Link to="/connexion">Changer</Link></div>
    {error && <div className="diagnostic-error" role="alert"><p>{error}</p><Link to="/connexion">Vérifier la connexion</Link>
      {!context && <button className="text-button" onClick={() => { setError(''); setAttempt(v => v + 1) }}>Réessayer</button>}</div>}
    {!context && !error && <p role="status">Chargement des fenêtres disponibles…</p>}
    {context && !context.available && <div className="diagnostics-empty"><h3>Aucune source compatible configurée</h3><p>Le Modèle 1 v2 nécessite l’extrait PVDAQ qualifié et les trois mesures associées. Aucun résultat n’est inventé pour cette installation.</p></div>}
    {context?.available && <>
      {!context.inferenceConfigured && <p className="diagnostic-error">Le service d’analyse n’est pas configuré. Contactez l’administrateur.</p>}
      <form className="diagnostic-form" onSubmit={submit}>
        <label>Date locale du site<select aria-label="Date du diagnostic" value={day} disabled={busy} onChange={event => { resetResult(); setDay(event.target.value); setAt('') }}>
          {days.map(value => <option key={value} value={value}>{formatDate(value)}</option>)}</select></label>
        <label>Fenêtre d’une heure<select aria-label="Fenêtre du diagnostic" value={at} disabled={busy} onChange={event => { resetResult(); setAt(event.target.value) }} required>
          <option value="">Choisir une fenêtre</option>{context.intervals.filter(i => i.localDay === day).map(i => <option key={i.lastIntervalUtc} value={i.lastIntervalUtc}>{windowLabel(i.lastIntervalUtc)}</option>)}</select></label>
        <button className="button button-primary" type="submit" disabled={busy || !at || !context.inferenceConfigured}>
          {busy ? <LoaderCircle size={17} className="diagnostic-spinner" /> : <Activity size={17} />}{busy ? 'Analyse en cours…' : 'Lancer l’analyse'}</button>
      </form>
      <p className="diagnostic-scope">Quatre intervalles de 15 minutes · heure du site UTC−7. Les mesures sont lues dans la base ; cette analyse ne porte pas sur une installation connectée en direct.</p>
      {result && <><SavedAnalysis value={result} /><AnalysisResult result={result} /></>}
      {!result && !busy && !error && <div className="diagnostic-ready"><RefreshCw size={22} /><p>Choisissez une fenêtre puis lancez l’analyse. Le modèle peut produire un signalement ou s’abstenir si les données sont insuffisantes.</p></div>}
      {busy && <p className="diagnostic-loading" role="status">Lecture des mesures et calcul de la référence de puissance…</p>}
    </>}
  </div>
}

export function DiagnosticsWorkspace() {
  const { installation, checking } = useInstallation()
  if (checking) return <p className="diagnostic-loading" role="status">Vérification de l’installation…</p>
  if (!installation) return <div className="diagnostics-empty"><ShieldAlert size={30} /><h3>Choisissez une installation autorisée</h3>
    <p>Connectez-vous puis sélectionnez votre installation pour consulter ses analyses.</p><Link className="button button-primary" to="/connexion">Se connecter <ArrowRight size={15} /></Link></div>
  return <Workspace key={installation.id} siteId={installation.id} name={installation.name} />
}
