import { useEffect, useState } from 'react'
import { Activity, Clock3, Database } from 'lucide-react'
import { Link } from 'react-router'
import { InstallationReadError } from '../../services/installations'
import { describeObservationAge, readMonitorSnapshot, type MonitorSnapshot } from '../../services/monitoring'
import { watchMonitor } from '../../services/monitorStream'

const REFRESH_MS = 15_000
type State = 'loading' | 'ready' | 'disconnected' | 'unauthenticated' | 'forbidden'
function dateUtc(value: string | null): string {
  return value ? new Date(value).toISOString().replace('T', ' ').replace('Z', ' UTC') : 'Indisponible'
}
function sourceLabel(snapshot: MonitorSnapshot): string {
  if (snapshot.sourceKind === 'PUBLIC_DATASET' && snapshot.generationMethod === 'DATASET_REPLAY') return 'Rejeu de données historiques'
  if (snapshot.sourceKind === 'DEMO') return 'Données de démonstration'
  if (snapshot.sourceKind === 'SIMULATED') return 'Données simulées'
  if (snapshot.sourceKind === 'PHYSICAL') return 'Source physique · fraîcheur non qualifiée'
  return 'Origine à vérifier'
}
function valueText(snapshot: MonitorSnapshot): string {
  const point = snapshot.observation
  if (!point || point.qualityStatus !== 'VALID') return 'Indisponible'
  const value = point.valueNumeric ?? point.valueEnum ?? (point.valueBoolean === null ? null : String(point.valueBoolean))
  return value === null ? 'Indisponible' : `${value}${snapshot.canonicalUnit ? ` ${snapshot.canonicalUnit}` : ''}`
}

export function SensorMonitoring({ site, equipment, sensor, source }: { site: string, equipment: string, sensor: string, source: string }) {
  const [data, setData] = useState<MonitorSnapshot | null>(null)
  const [state, setState] = useState<State>('loading')
  const [attempt, setAttempt] = useState(0)
  const [streaming, setStreaming] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    let inFlight = false
    let queued = false
    let closeStream = () => {}
    async function refresh() {
      if (controller.signal.aborted) return
      if (inFlight) { queued = true; return }
      if (timer) { clearTimeout(timer); timer = undefined }
      inFlight = true
      try {
        const result = await readMonitorSnapshot(site, equipment, sensor, source, controller.signal)
        if (!controller.signal.aborted) { setData(result); setState('ready') }
      } catch (error) {
        if (controller.signal.aborted) return
        if (error instanceof InstallationReadError && (error.kind === 'unauthenticated' || error.kind === 'forbidden')) {
          setData(null); setState(error.kind); setStreaming(false); closeStream(); controller.abort(); return
        }
        setState('disconnected')
      } finally {
        inFlight = false
      }
      if (!controller.signal.aborted && queued) { queued = false; void refresh() }
      else if (!controller.signal.aborted) timer = setTimeout(() => void refresh(), REFRESH_MS)
    }
    void refresh()
    try {
      closeStream = watchMonitor({ site, equipment, sensor, source }, {
        onOpen: () => { setStreaming(true); void refresh() },
        onDisconnect: () => { setStreaming(false); void refresh() },
        onChanged: () => void refresh(),
        onRevoked: () => { controller.abort(); setData(null); setState('forbidden'); setStreaming(false) },
      })
    } catch { setStreaming(false) }
    return () => { controller.abort(); closeStream(); if (timer) clearTimeout(timer) }
  }, [site, equipment, sensor, source, attempt])
  return <section className="sensor-monitor" aria-labelledby={`monitor-${sensor}`}>
    <div className="sensor-monitor-heading"><div><span className="sensor-monitor-icon"><Activity size={17} /></span>
      <h5 id={`monitor-${sensor}`}>Surveillance de la mesure</h5></div>
      <span className={`sensor-monitor-state ${state === 'ready' ? 'is-connected' : ''}`}>
        {state === 'ready' ? 'Serveur accessible' : state === 'loading' ? 'Connexion…' : 'Lecture indisponible'}
      </span></div>
    {state === 'loading' && !data && <p role="status">Lecture de la dernière mesure enregistrée…</p>}
    {state === 'disconnected' && <div role="alert" className="sensor-monitor-warning">
      <p>Connexion au serveur indisponible. {data ? 'La dernière lecture connue est conservée ci-dessous.' : 'Aucune lecture ne peut être confirmée.'}</p>
      <button className="text-button" onClick={() => { setState('loading'); setAttempt(value => value + 1) }}>Réessayer</button>
    </div>}
    {(state === 'unauthenticated' || state === 'forbidden') && <div role="alert" className="sensor-monitor-warning">
      <p>{state === 'unauthenticated' ? 'Votre session a expiré.' : 'Vous n’avez plus accès à cette installation.'}</p><Link to="/connexion">Revenir à la connexion</Link>
    </div>}
    {data && <>
      <div className="sensor-monitor-origin"><Database size={15} /><strong>{sourceLabel(data)}</strong><span>{data.sourceKind} · {data.generationMethod ?? '—'}</span></div>
      {data.observation ? <div className="sensor-monitor-grid">
        <div><span>Dernière valeur enregistrée</span><strong>{valueText(data)}</strong></div>
        <div><span>Qualité</span><strong>{data.observation.qualityStatus === 'VALID' ? 'Valide' : data.observation.qualityStatus === 'MISSING' ? 'Manquante' : 'Invalide'}</strong></div>
        <div><span>Date de mesure</span><strong>{dateUtc(data.observation.observedAt)}</strong></div>
        <div><span>Reçue par la plateforme</span><strong>{dateUtc(data.observation.receivedAt)}</strong></div>
        <div><span>Âge au dernier contrôle</span><strong>{describeObservationAge(data.snapshotAt, data.observation.observedAt)}</strong></div>
      </div> : <p className="sensor-monitor-empty">Aucune mesure enregistrée pour cette source et ce capteur.</p>}
      {(!data.sourceActive || !data.sensorActive) && <p className="sensor-monitor-warning">Source ou capteur inactif dans le référentiel.</p>}
      <p className="sensor-monitor-note"><Clock3 size={14} />Dernière réponse du serveur : {dateUtc(data.snapshotAt)} · {state !== 'ready' ? 'Actualisation non confirmée' : streaming ? 'Flux de mise à jour connecté' : 'Flux indisponible · vérification périodique à 15 secondes'}.</p>
      <p className="sensor-monitor-note">La disponibilité du serveur ne confirme pas le fonctionnement de l’équipement. L’état de fraîcheur physique reste à qualifier.</p>
    </>}
  </section>
}
