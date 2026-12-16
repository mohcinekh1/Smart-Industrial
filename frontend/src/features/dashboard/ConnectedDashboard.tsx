import { lazy, Suspense, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { Activity, Database, FileText, Info, Sun, Thermometer, Zap } from 'lucide-react'
import { useInstallation } from '../../app/InstallationContext'
import { MetricCard } from './MetricCard'
import { ChannelTable } from './ChannelTable'
import { QualityPanel } from './QualityPanel'
import { Dialog } from '../../components/ui/Dialog'
import { SegmentedControl } from '../../components/ui/SegmentedControl'
import type { MeasurementKey, Observation } from '../../shared/types'
import { formatDate } from '../../shared/format'
import { summarize } from './dashboard-data'
import { PVDAQ_DAYS } from './pvdaq-connected-data'
import { loadPvdaqDay } from './pvdaq-connected-api'

const ProductionChart = lazy(() => import('./ProductionChart'))
const metrics = [{ value: 'acPowerKw', label: 'Puissance AC' }, { value: 'irradianceWm2', label: 'Irradiance' }] as const

function PvdaqView({ site }: { site: string }) {
  const [day, setDay] = useState<string>('2024-10-21')
  const [metric, setMetric] = useState<MeasurementKey>('acPowerKw')
  const [data, setData] = useState<{ day: string, rows: Observation[] } | null>(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [qualityOpen, setQualityOpen] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    loadPvdaqDay(site, day, controller.signal).then(rows => setData({ day, rows })).catch((cause: unknown) => {
      if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : 'Lecture impossible')
    })
    return () => controller.abort()
  }, [site, day, attempt])
  const rows = data?.day === day && !error ? data.rows : null
  const summary = rows ? summarize(rows, 15) : null
  const missing = rows?.filter(row => row.acPowerKw === null || row.irradianceWm2 === null || row.temperatureC === null) ?? []
  return <>
    <div className="dashboard-filters"><label className="inline-field"><span>Date locale du site</span>
      <select aria-label="Date locale du site" value={day} onChange={event => { setError(''); setData(null); setDay(event.target.value) }}>
        {PVDAQ_DAYS.map(date => <option key={date} value={date}>{formatDate(date)}</option>)}
      </select></label><Link className="button" to={`/dashboard/connected/report?from=${day}&to=${day}`}><FileText size={17} />Rapport de supervision</Link></div>
    {error && <section className="panel screen-state" role="alert"><h2>Impossible de lire les données</h2><p>{error}</p>
      <button className="button button-primary" onClick={() => { setError(''); setData(null); setAttempt(value => value + 1) }}>Réessayer</button><Link to="/connexion">Vérifier la connexion</Link></section>}
    {!rows && !error && <section className="panel screen-state" role="status"><p>Chargement des observations historiques…</p></section>}
    {rows && summary && <>
      <div className="metrics-grid">
        <MetricCard label="Pic de puissance AC" value={summary.peakPower} unit="kW" icon={Zap} note="Maximum des mesures valides" />
        <MetricCard label="Énergie estimée" value={summary.observedEnergy} unit="kWh" icon={Activity} teal note={`${summary.powerCount}/96 créneaux de puissance valides`} />
        <MetricCard label="Irradiance maximale" value={summary.peakIrradiance} unit="W/m²" icon={Sun} note="Plan des panneaux" />
        <MetricCard label="Température moyenne" value={summary.meanTemperature} unit="°C" icon={Thermometer} teal note="Mesures ambiantes valides" />
      </div>
      <div className="analysis-grid"><section className="panel production-panel" aria-labelledby="connected-chart-heading">
        <div className="panel-heading chart-heading"><div><h2 id="connected-chart-heading">Production historique</h2><p>{formatDate(day)} · heure du site UTC−7</p></div>
          <SegmentedControl label="Mesure du graphique" value={metric} options={metrics} onChange={setMetric} /></div>
        <Suspense fallback={<div className="chart-loading" role="status">Chargement de la courbe…</div>}>
          <ProductionChart observations={rows} metric={metric} period="day" />
        </Suspense><div className="chart-footer"><span>Les lacunes interrompent la courbe.</span></div>
      </section><QualityPanel observations={rows} onInspect={() => setQualityOpen(true)} /></div>
      <div className="details-grid"><ChannelTable observations={rows} /><section className="panel reading-panel"><div className="panel-heading"><h2>Source des données</h2></div>
        <p className="reading-note">PVDAQ 2107 · données publiques historiques · CC BY 4.0. L’énergie additionne les quarts d’heure valides ; les lacunes ne sont pas estimées.</p>
        <Link className="button" to="/equipment/connected">Consulter les équipements</Link></section></div>
      <Dialog open={qualityOpen} onClose={() => setQualityOpen(false)} title="Créneaux incomplets ou invalides">
        <p className="dialog-description">{missing.length} créneaux sur 96 ont au moins une mesure absente ou invalide.</p>
        <div className="table-scroll"><table className="missing-table"><thead><tr><th>Heure du site</th><th>Mesures indisponibles</th></tr></thead><tbody>
          {missing.map(row => <tr key={row.timestampUtc}><td>{row.timestampLocal.slice(11, 16)}</td><td>{[row.acPowerKw === null ? 'Puissance AC' : '', row.irradianceWm2 === null ? 'Irradiance POA' : '', row.temperatureC === null ? 'Température' : ''].filter(Boolean).join(', ')}</td></tr>)}
        </tbody></table></div>
      </Dialog>
    </>}
  </>
}

export function ConnectedDashboard() {
  const { installation, checking } = useInstallation()
  return <main id="main-content" className="dashboard" tabIndex={-1}>
    <div className="page-heading"><div><h1>Dashboard solaire</h1><p>Production, conditions météo et qualité des mesures.</p></div></div>
    {checking && <section className="panel screen-state" role="status">Vérification de l’installation…</section>}
    {!checking && !installation && <section className="panel screen-state"><h2>Aucune installation sélectionnée</h2><Link className="button button-primary" to="/connexion">Se connecter et choisir</Link></section>}
    {!checking && installation && installation.code !== 'pvdaq-2107-2024-public' && <section className="panel screen-state"><h2>Dashboard non disponible pour cette installation</h2><p>Les mesures disponibles dans cet espace concernent le site PVDAQ 2107.</p><Link to="/connexion">Changer d’installation</Link></section>}
    {!checking && installation && installation.code === 'pvdaq-2107-2024-public' && <>
      <div className="demo-banner" role="note"><Info size={17} /><p><strong>Données publiques historiques</strong><span> — {installation.name} · 20 au 22 octobre 2024 · pas de temps réel.</span></p></div>
      <PvdaqView key={installation.id} site={installation.id} />
      <footer className="dashboard-footer"><span><Database size={13} />PVDAQ 2107 · observations historiques</span><span>Fuseau du site : America/Los_Angeles</span></footer>
    </>}
  </main>
}
