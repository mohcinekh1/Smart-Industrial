import { lazy, Suspense, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router'
import { Database, Layers } from 'lucide-react'
import { useInstallation } from '../../app/InstallationContext'
import { readEquipment, readSensors, readSensorSources, readObservations, type EquipmentRecord, type Page, type SensorRecord, type SensorSource, type ObservationPage } from '../../services/equipment'
import { InstallationReadError } from '../../services/installations'
import { SensorMonitoring } from './SensorMonitoring'
import './connected-equipment.css'
import './equipment.css'
import './equipment-twin.css'
import { EquipmentVisuals } from './EquipmentVisuals'
const EquipmentTwin = lazy(() => import('./EquipmentTwin').then(module => ({ default: module.EquipmentTwin })))

function describeError(cause: unknown): string {
  if (cause instanceof InstallationReadError && cause.kind === 'unauthenticated') return 'Votre session a expiré. Reconnectez-vous pour continuer.'
  if (cause instanceof InstallationReadError && cause.kind === 'forbidden') return 'Vous n’avez plus accès à cette installation.'
  return 'Impossible de charger ces informations. Vérifiez la connexion au serveur et réessayez.'
}

function SensorReadings({ siteId, equipmentId, sensor }: { siteId: string, equipmentId: string, sensor: SensorRecord }) {
  const [sources, setSources] = useState<Page<SensorSource> | null>(null)
  const [sourcePage, setSourcePage] = useState(0)
  const [sourceId, setSourceId] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [result, setResult] = useState<ObservationPage | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const controller = useRef<AbortController | null>(null)
  useEffect(() => {
    const current = new AbortController()
    readSensorSources(siteId, equipmentId, sensor.id, sourcePage, current.signal).then(value => {
      if (current.signal.aborted) return
      setSources(value)
      const historical = value.items.filter(source => source.code === 'pvdaq-2107-prepared-2024')
      const selected = historical.length === 1 ? historical[0] : value.items.length === 1 ? value.items[0] : null
      if (selected) {
        setSourceId(selected.id)
        if (selected.code === 'pvdaq-2107-prepared-2024') { setFrom('2024-10-21'); setTo('2024-10-21') }
      }
    }).catch((cause: unknown) => {
      if (!current.signal.aborted) setError(describeError(cause))
    })
    return () => current.abort()
  }, [siteId, equipmentId, sensor.id, sourcePage, attempt])
  useEffect(() => () => controller.current?.abort(), [])

  async function load(after?: string) {
    const start = new Date(`${from}T00:00:00Z`)
    const lastDay = new Date(`${to}T00:00:00Z`)
    const end = new Date(lastDay.getTime() + 86400000)
    if (!sourceId || !from || !to || Number.isNaN(start.getTime()) || Number.isNaN(end.getTime()) || start >= end || end.getTime() - start.getTime() > 31 * 86400000) {
      setError('Choisissez une source et une période valide de 31 jours maximum.'); return
    }
    controller.current?.abort()
    const current = new AbortController(); controller.current = current
    setBusy(true); setError(''); setResult(null)
    try { const data = await readObservations(siteId, sensor.id, sourceId, start.toISOString(), end.toISOString(), after, current.signal); if (!current.signal.aborted) setResult(data) }
    catch (cause) { if (!current.signal.aborted) setError(describeError(cause)) }
    finally { if (!current.signal.aborted) setBusy(false) }
  }
  function submit(event: FormEvent<HTMLFormElement>) { event.preventDefault(); void load() }
  function changeSourcePage(next: number) { setSources(null); setSourceId(''); setResult(null); setError(''); setSourcePage(next) }
  return <div className="connected-readings"><h4>Consulter les mesures : {sensor.name}</h4>
    {error && <p role="alert">{error}</p>}
    {!sources && !error && <p role="status">Chargement des sources…</p>}
    {!sources && error && <button className="text-button" onClick={() => { setError(''); setAttempt(value => value + 1) }}>Réessayer</button>}
    {sources && sources.items.length === 0 && <p>Aucune source associée à ce capteur sur cette page.</p>}
    {sources && <><form className="connected-form" onSubmit={submit}>
      <label>Source <select value={sourceId} disabled={busy} onChange={event => { setSourceId(event.target.value); setResult(null) }} required>
        <option value="">Sélectionner une source</option>{sources.items.map(source => <option key={source.id} value={source.id}>{source.code} · {source.sourceKind} · v{source.version}</option>)}
      </select></label>
      <label>Du (UTC) <input type="date" value={from} disabled={busy} onChange={event => { setFrom(event.target.value); setResult(null) }} required /></label>
      <label>Au (UTC, inclus) <input type="date" value={to} disabled={busy} onChange={event => { setTo(event.target.value); setResult(null) }} required /></label>
      <button type="submit" disabled={busy || !sources.items.length}>{busy ? 'Chargement…' : 'Afficher les mesures'}</button>
    </form><div className="connected-pagination"><button disabled={busy || sourcePage === 0} onClick={() => changeSourcePage(sourcePage - 1)}>Sources précédentes</button><span>Sources · page {sourcePage + 1}</span><button disabled={busy || sources.items.length < sources.size} onClick={() => changeSourcePage(sourcePage + 1)}>Sources suivantes</button></div></>}
    {sourceId && <SensorMonitoring key={`${siteId}-${equipmentId}-${sensor.id}-${sourceId}`} site={siteId} equipment={equipmentId} sensor={sensor.id} source={sourceId} />}
    {busy && <p role="status">Chargement des mesures…</p>}
    {result && result.items.length === 0 && <p>Aucune mesure pour cette période.</p>}
    {result && result.items.length > 0 && <div className="connected-table-wrap"><table><thead><tr><th>Heure UTC</th><th>Valeur</th><th>Qualité</th><th>Origine</th></tr></thead><tbody>
      {result.items.map(item => <tr key={item.observedAt}><td>{item.observedAt}</td><td>{item.valueNumeric ?? item.valueEnum ?? (item.valueBoolean === null ? '—' : String(item.valueBoolean))} {item.canonicalUnit ?? ''}</td><td>{item.qualityStatus}{item.qualityReason ? ` · ${item.qualityReason}` : ''}</td><td>{item.sourceKind} · {item.generationMethod ?? '—'}</td></tr>)}
    </tbody></table></div>}
    {result?.nextAfter && <button className="text-button" disabled={busy} onClick={() => void load(result.nextAfter ?? undefined)}>Page de mesures suivante</button>}
    <p className="connected-note">Dates en UTC ; une valeur absente n’est pas remplacée par zéro. La source indique l’origine des données.</p>
  </div>
}

function Sensors({ siteId, equipmentId }: { siteId: string, equipmentId: string }) {
  const [page, setPage] = useState(0)
  const [result, setResult] = useState<Page<SensorRecord> | null>(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [selectedSensor, setSelectedSensor] = useState<SensorRecord | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    readSensors(siteId, equipmentId, page, controller.signal).then(setResult).catch((cause: unknown) => {
      if (!controller.signal.aborted) setError(describeError(cause))
    })
    return () => controller.abort()
  }, [siteId, equipmentId, page, attempt])
  function go(next: number) { setError(''); setResult(null); setSelectedSensor(null); setPage(next) }
  return <div className="connected-sensors"><h3>Capteurs associés</h3>
    {error && <div role="alert"><p>{error}</p><button className="text-button" onClick={() => { setError(''); setAttempt(value => value + 1) }}>Réessayer</button> <Link to="/connexion">Connexion</Link></div>}
    {!result && !error && <p role="status">Chargement des capteurs…</p>}
    {result && result.items.length === 0 && <p>Aucun capteur enregistré sur cette page.</p>}
    {result && result.items.length > 0 && <ul>{result.items.map(sensor => <li key={sensor.id}>
      <strong>{sensor.name}</strong><span>{sensor.code} · {sensor.dimension} · {sensor.canonicalUnit ?? 'sans unité'} · {sensor.active ? 'actif dans le référentiel' : 'inactif dans le référentiel'}</span>
      <button className="text-button" onClick={() => setSelectedSensor(current => current?.id === sensor.id ? null : sensor)}>{selectedSensor?.id === sensor.id ? 'Masquer les mesures' : 'Consulter les mesures'}</button>
    </li>)}</ul>}
    {result && <div className="connected-pagination"><button disabled={page === 0} onClick={() => go(page - 1)}>Précédent</button><span>Page {page + 1}</span><button disabled={result.items.length < result.size} onClick={() => go(page + 1)}>Suivant</button></div>}
    {selectedSensor && <SensorReadings key={selectedSensor.id} siteId={siteId} equipmentId={equipmentId} sensor={selectedSensor} />}
  </div>
}

function EquipmentList({ siteId }: { siteId: string }) {
  const [page, setPage] = useState(0)
  const [result, setResult] = useState<Page<EquipmentRecord> | null>(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [expanded, setExpanded] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    readEquipment(siteId, page, controller.signal).then(setResult).catch((cause: unknown) => {
      if (!controller.signal.aborted) setError(describeError(cause))
    })
    return () => controller.abort()
  }, [siteId, page, attempt])
  function go(next: number) { setError(''); setResult(null); setExpanded(''); setPage(next) }
  return <section className="panel connected-list" aria-labelledby="connected-list-heading">
    <h2 id="connected-list-heading">Équipements enregistrés</h2>
    <p>Lecture du référentiel de l’installation sélectionnée.</p>
    {error && <div className="connected-state" role="alert"><p>{error}</p><button className="text-button" onClick={() => { setError(''); setAttempt(value => value + 1) }}>Réessayer</button> <Link to="/connexion">Connexion</Link></div>}
    {!result && !error && <p className="connected-state" role="status">Chargement des équipements…</p>}
    {result && result.items.length === 0 && <p className="connected-state">Aucun équipement enregistré sur cette page.</p>}
    {result?.items.map(item => <div className="connected-row" key={item.id}>
      <button className="connected-row-button" aria-expanded={expanded === item.id} onClick={() => setExpanded(current => current === item.id ? '' : item.id)}>
        <span className="connected-row-icon"><Layers size={19} /></span><span><strong>{item.name}</strong><small>Code : {item.code} · {item.active ? 'actif dans le référentiel' : 'inactif dans le référentiel'}</small></span>
        <span className="connected-action">{expanded === item.id ? 'Masquer' : 'Voir les capteurs'}</span>
      </button>
      {expanded === item.id && <Sensors key={`${siteId}-${item.id}`} siteId={siteId} equipmentId={item.id} />}
    </div>)}
    {result && <div className="connected-pagination"><button disabled={page === 0} onClick={() => go(page - 1)}>Précédent</button><span>Page {page + 1}</span><button disabled={result.items.length < result.size} onClick={() => go(page + 1)}>Suivant</button></div>}
  </section>
}

export function ConnectedEquipment() {
  const { installation, checking } = useInstallation()
  const [params, setParams] = useSearchParams(), view = params.get('view') ?? 'inventory'
  return <main id="main-content" className="dashboard connected-equipment" tabIndex={-1}>
    <div className="page-heading"><div><h1>Équipements de l’installation</h1><p>Équipements, capteurs et mesures de votre installation.</p></div></div>
    {checking && <div className="panel connected-state" role="status">Vérification de l’installation sélectionnée…</div>}
    {!checking && !installation && <div className="panel connected-state"><p>Aucune installation autorisée sélectionnée. Connectez-vous et choisissez-en une pour consulter ses équipements.</p><Link className="session-entry" to="/connexion">Choisir une installation</Link></div>}
    {!checking && installation && <>
      {view === 'inventory' && <div className="connected-banner"><Database size={19} /><p><strong>{installation.name}</strong> · {installation.code}<br />Choisissez un équipement, puis un capteur pour consulter ses mesures</p><Link to="/connexion">Changer</Link></div>}
      <nav className="equipment-page-tabs" aria-label="Vues des équipements"><button aria-pressed={view === 'inventory'} onClick={() => setParams({})}>Équipements et capteurs</button><button aria-pressed={view === 'twin'} onClick={() => setParams({ view: 'twin' })}>Visualisation 3D</button><button aria-pressed={view === 'guide'} onClick={() => setParams({ view: 'guide' })}>Guide des composants</button></nav>
      {view === 'twin' ? <Suspense fallback={<p role="status">Chargement de la visualisation…</p>}><EquipmentTwin key={installation.id} site={installation.id} /></Suspense> : view === 'guide' ? <EquipmentVisuals /> : <EquipmentList key={installation.id} siteId={installation.id} />}
      <p className="connected-footnote">L’état « actif » concerne le référentiel et ne confirme pas le fonctionnement de l’équipement. Chaque source précise l’origine et les dates de ses mesures.</p>
    </>}
  </main>
}
