import { lazy, Suspense, useState } from 'react'
import { Link } from 'react-router'
import {
  Activity, ArrowDownToLine, CalendarDays, CircleAlert, CircleHelp,
  Database, FileClock, Info, LoaderCircle, Play, Sun, Thermometer, WifiOff, Zap,
} from 'lucide-react'
import fixture from '../../demo/pvdaq-demo.json'
import { Badge } from '../../components/ui/Badge'
import type { Tone } from '../../components/ui/Badge'
import { Dialog } from '../../components/ui/Dialog'
import { SegmentedControl } from '../../components/ui/SegmentedControl'
import type { DemoScenario, MeasurementKey, Period, ScreenState } from '../../shared/types'
import { formatDate, formatNumber } from '../../shared/format'
import { selectObservations, summarize, observationsCsv } from './dashboard-data'
import { MetricCard } from './MetricCard'
import { QualityPanel } from './QualityPanel'
import { ChannelTable } from './ChannelTable'
import { DemoControls } from './DemoControls'

const ProductionChart = lazy(() => import('./ProductionChart'))
const days = [...new Set(fixture.observations.map(row => row.timestampLocal.slice(0, 10)))]
const periods = [{ value: 'day', label: 'Journée' }, { value: 'afternoon', label: 'Après-midi' }] as const
const metrics = [{ value: 'acPowerKw', label: 'Puissance AC' }, { value: 'irradianceWm2', label: 'Irradiance' }] as const
const scenarios: Record<DemoScenario, { label: string, tone: Tone, message: string }> = {
  normal: { label: 'Historique disponible', tone: 'green', message: '' },
  warning: { label: 'Avertissement DEMO', tone: 'amber', message: 'Scénario d’interface — un avertissement est illustré pour vérifier sa lisibilité.' },
  critical: { label: 'Critique DEMO', tone: 'red', message: 'Scénario d’interface — l’état critique est illustré pour tester la présentation des priorités.' },
  offline: { label: 'Hors ligne DEMO', tone: 'neutral', message: 'Scénario d’interface — la source est hors ligne. L’historique reste consultable avec sa date d’origine.' },
}
const screenMessages = {
  loading: { title: 'Chargement des mesures', text: 'État de chargement du scénario de démonstration.', icon: LoaderCircle },
  empty: { title: 'Aucune mesure à afficher', text: 'Le scénario illustre une sélection sans données disponibles.', icon: Database },
  error: { title: 'Les mesures n’ont pas pu être chargées', text: 'Le scénario illustre une erreur de lecture. Vous pouvez rétablir la démonstration.', icon: CircleAlert },
  unavailable: { title: 'Source indisponible', text: 'Le scénario illustre une source dont les données sont indisponibles.', icon: WifiOff },
}

function DataState({ state, onRestore }: { state: Exclude<ScreenState, 'ready'>, onRestore: () => void }) {
  const message = screenMessages[state]
  return <section className="panel screen-state" aria-live="polite">
    <message.icon size={35} className={state === 'loading' ? 'spin' : ''} />
    <h2>{message.title}</h2>
    <p>{message.text}</p>
    <button className="button button-primary" onClick={onRestore}>Rétablir la démonstration</button>
  </section>
}

export function Dashboard() {
  const [day, setDay] = useState('2024-10-21')
  const [period, setPeriod] = useState<Period>('day')
  const [metric, setMetric] = useState<MeasurementKey>('acPowerKw')
  const [screen, setScreen] = useState<ScreenState>('ready')
  const [scenario, setScenario] = useState<DemoScenario>('normal')
  const [demoOpen, setDemoOpen] = useState(false)
  const [qualityOpen, setQualityOpen] = useState(false)
  const observations = selectObservations(fixture.observations, day, period)
  const summary = summarize(observations, fixture.intervalMinutes)
  const last = observations.at(-1)
  const missing = observations.filter(row =>
    row.acPowerKw === null || row.irradianceWm2 === null || row.temperatureC === null)
  const state = scenarios[scenario]

  function exportCsv() {
    const file = new Blob(['\uFEFF' + observationsCsv(observations)], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(file)
    const link = document.createElement('a')
    link.href = url
    link.download = `pvdaq2107-${day}-${period}.csv`
    link.click()
    // Laisser le navigateur récupérer le Blob avant de libérer son URL.
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  return <main id="main-content" className="dashboard" tabIndex={-1}>
    <div className="page-heading">
      <div><h1>Dashboard solaire</h1><p>Production et qualité des mesures.</p></div>
      <button className="button button-outline" onClick={() => setDemoOpen(true)}>
        <Play size={15} />Mode démonstration
      </button>
    </div>

    <div className="demo-banner" role="note"><Info size={17} />
      <p><strong>Données DEMO</strong><span> — aperçu historique du site PVDAQ 2107.</span></p>
      <Badge tone="blue">15 min</Badge>
    </div>
    <p><Link className="session-entry" to="/dashboard/connected">Ouvrir le Dashboard historique connecté</Link></p>

    <div className="dashboard-filters">
      <label className="inline-field"><span>Site</span><span className="select-with-icon"><Sun size={16} />
        <select aria-label="Site" defaultValue="2107"><option value="2107">PVDAQ 2107</option></select></span>
      </label>
      <label className="inline-field"><span>Date</span><span className="select-with-icon"><CalendarDays size={16} />
        <select aria-label="Date" value={day} onChange={event => setDay(event.target.value)}>
          {days.map(date => <option value={date} key={date}>{formatDate(date)}</option>)}
        </select></span>
      </label>
      <div className="inline-field period-field"><span>Période</span>
        <SegmentedControl label="Période" value={period} options={periods} onChange={setPeriod} />
      </div>
    </div>

    {scenario !== 'normal' ? <div className={`scenario-message scenario-${scenario}`} role="status">
      {scenario === 'offline' ? <WifiOff size={18} /> : <CircleAlert size={18} />}
      <p>{state.message}</p>
    </div> : null}

    {screen === 'ready' ? <>
      <div className="metrics-grid">
        <MetricCard label="Pic de puissance AC" value={summary.peakPower} unit="kW" icon={Zap}
          note="Maximum sur la période" />
        <MetricCard label="Énergie estimée" value={summary.observedEnergy} unit="kWh" icon={Activity} teal
          note={`${summary.powerCount}/${observations.length} créneaux de puissance disponibles`} />
        <MetricCard label="Irradiance maximale" value={summary.peakIrradiance} unit="W/m²" icon={Sun}
          note="Plan des panneaux" />
        <MetricCard label="Température moyenne" value={summary.meanTemperature} unit="°C" icon={Thermometer} teal
          note="Mesures météo disponibles" />
      </div>

      <div className="analysis-grid">
        <section className="panel production-panel" aria-labelledby="production-heading">
          <div className="panel-heading chart-heading"><div><h2 id="production-heading">Production photovoltaïque</h2>
            <p>{formatDate(day)} · {period === 'day' ? '00:00–24:00' : '12:00–18:00'} · heure du site</p></div>
            <SegmentedControl label="Mesure du graphique" value={metric} options={metrics} onChange={setMetric} />
          </div>
          <Suspense fallback={<div className="chart-loading" role="status"><LoaderCircle size={18} />Chargement de la courbe</div>}>
            <ProductionChart observations={observations} metric={metric} period={period} />
          </Suspense>
          <div className="chart-footer"><span><i className={metric === 'acPowerKw' ? 'legend-line' : 'legend-line teal'} />
            {metric === 'acPowerKw' ? 'Puissance AC mesurée' : 'Irradiance POA mesurée'}</span>
            <button className="text-button" onClick={exportCsv}><ArrowDownToLine size={14} />Exporter le CSV</button>
          </div>
        </section>
        <QualityPanel observations={observations} onInspect={() => setQualityOpen(true)} />
      </div>

      <div className="details-grid">
        <ChannelTable observations={observations} />
        <section className="panel reading-panel" aria-labelledby="reading-heading">
          <div className="panel-heading"><h2 id="reading-heading">Lecture du site</h2><Badge tone={state.tone}>{state.label}</Badge></div>
          <div className="reading-body"><span className="reading-icon"><FileClock size={23} /></span><div>
            <strong>Dernier créneau consulté</strong><p>{formatDate(day)} à {last?.timestampLocal.slice(11, 16)}.</p>
          </div></div>
          <p className="reading-note">Consultez les trois analyses solaires et leur historique. Chaque modèle conserve ses propres données, son périmètre et ses limites.</p>
          <Link className="button" to="/diagnostics"><Activity size={16} />Ouvrir Diagnostic IA</Link>
        </section>
      </div>
    </> : <DataState state={screen} onRestore={() => { setScreen('ready'); setScenario('normal') }} />}

    <footer className="dashboard-footer"><span><Database size={13} />PVDAQ 2107 · observations historiques · CC BY 4.0</span>
      <span><CircleHelp size={13} />Heure du site · UTC−7</span></footer>

    <DemoControls open={demoOpen} onClose={() => setDemoOpen(false)} screen={screen}
      onScreen={setScreen} scenario={scenario} onScenario={setScenario} />
    <Dialog open={qualityOpen} onClose={() => setQualityOpen(false)} title="Créneaux incomplets">
      <p className="dialog-description">{summary.incomplete} créneaux sur {observations.length} comportent au moins une mesure absente,
        le {formatDate(day)} sur la période sélectionnée.</p>
      <div className="table-scroll"><table className="missing-table"><thead>
        <tr><th>Heure du site</th><th>Mesures absentes</th></tr></thead><tbody>
        {missing.map(row => <tr key={row.timestampUtc}><td>{row.timestampLocal.slice(11, 16)}</td><td>
          {[row.acPowerKw === null ? 'Puissance AC' : '', row.irradianceWm2 === null ? 'Irradiance POA' : '',
            row.temperatureC === null ? 'Température' : ''].filter(Boolean).join(', ')}
        </td></tr>)}
      </tbody></table></div>
      <p className="muted-text">{formatNumber(summary.coverage)} % des créneaux disposent des trois mesures.</p>
    </Dialog>
  </main>
}
