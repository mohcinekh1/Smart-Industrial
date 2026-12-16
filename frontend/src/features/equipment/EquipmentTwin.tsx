import { lazy, Suspense, useEffect, useState } from 'react'
import { Database, Info, LoaderCircle, RotateCcw } from 'lucide-react'
import { loadPvdaqDaySnapshot, type PvdaqDaySnapshot } from '../dashboard/pvdaq-connected-api'
import { PVDAQ_DAYS } from '../dashboard/pvdaq-connected-data'
import { formatDate } from '../../shared/format'
import { solarComponents, type SolarComponentId } from '../simulation/solar-components'
import '../simulation/simulation.css'
import './equipment-twin.css'

const SolarScene = lazy(() => import('../simulation/SolarScene'))
const number = (value: number | null, unit: string) => value === null ? 'Indisponible' : `${new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 1 }).format(value)} ${unit}`
export function EquipmentTwin({ site }: { site: string }) {
  const [day, setDay] = useState('2024-10-21'), [slot, setSlot] = useState(48), [selected, setSelected] = useState<SolarComponentId>('meter')
  const [data, setData] = useState<PvdaqDaySnapshot | null>(null), [error, setError] = useState(false), [attempt, setAttempt] = useState(0), [camera, setCamera] = useState(0)
  useEffect(() => { const controller = new AbortController(); setData(null); setError(false)
    loadPvdaqDaySnapshot(site, day, controller.signal).then(value => { if (!controller.signal.aborted) setData(value) }).catch(() => { if (!controller.signal.aborted) setError(true) })
    return () => controller.abort()
  }, [site, day, attempt])
  const point = data?.observations[slot], component = solarComponents.find(c => c.id === selected)!
  return <section aria-label="Visualisation 3D et mesures du site"><div className="twin-context"><Info size={19} /><p><strong>Géométrie illustrative · mesures historiques PVDAQ.</strong> Valeurs du compteur et de la station météo ; aucune mesure individuelle attribuée aux panneaux.</p></div>
    <div className="twin-time-controls"><label>Date du site<select aria-label="Date de la visualisation 3D" value={day} onChange={e => setDay(e.target.value)}>{PVDAQ_DAYS.map(d => <option key={d} value={d}>{formatDate(d)}</option>)}</select></label><label>Heure du site<select aria-label="Heure de la visualisation 3D" value={slot} onChange={e => setSlot(Number(e.target.value))}>{Array.from({ length: 96 }, (_, i) => <option key={i} value={i}>{`${String(Math.floor(i / 4)).padStart(2, '0')}:${String(i % 4 * 15).padStart(2, '0')}`}</option>)}</select></label><span>Pas de 15 minutes · UTC−7</span></div>
    <div className="simulation-layout"><div className="panel simulation-viewer"><div className="simulation-view-heading"><div><h2>Repères de l’installation solaire</h2><p>Cliquez sur un composant ou utilisez la liste.</p></div></div><div className="scene-wrap"><Suspense fallback={<div role="status" className="scene-fallback"><LoaderCircle size={20} /> Chargement de la scène…</div>}><SolarScene key={camera} selected={selected} onSelect={setSelected} effects={null} /></Suspense></div><div className="simulation-view-footer"><p>Glisser pour tourner · molette pour zoomer.</p><button className="text-button" onClick={() => setCamera(n => n + 1)}><RotateCcw size={15} />Réinitialiser la vue</button></div></div>
      <aside className="panel twin-inspector"><h2>Composant et mesures</h2><div role="group" aria-label="Composant de la visualisation 3D" className="twin-component-options">{solarComponents.map(c => <button key={c.id} aria-pressed={selected === c.id} onClick={() => setSelected(c.id)}><c.icon size={18} />{c.name}</button>)}</div><h3>{component.name}</h3><p>{component.description}</p>
        {!data && !error && <p role="status">Lecture des mesures…</p>}{error && <div role="alert"><p>Les mesures de cette période sont indisponibles.</p><button className="text-button" onClick={() => setAttempt(v => v + 1)}>Réessayer</button></div>}
        {point && <><p className="twin-observed-time">{formatDate(day)} · {point.timestampLocal.slice(11, 16)} · heure du site</p>
          {selected === 'meter' && <div className="twin-measure"><span>Puissance AC au compteur du site</span><strong>{number(point.acPowerKw, 'kW')}</strong><small>{point.acPowerKw === null ? 'Mesure absente ou invalide sur cet intervalle.' : 'Moyenne mesurée sur quinze minutes.'}</small></div>}
          {selected === 'weather' && <><div className="twin-measure"><span>Irradiance dans le plan des panneaux</span><strong>{number(point.irradianceWm2, 'W/m²')}</strong></div><div className="twin-measure"><span>Température ambiante</span><strong>{number(point.temperatureC, '°C')}</strong></div></>}
          {(selected === 'panels' || selected === 'inverter') && <p className="twin-uninstrumented">Les observations disponibles concernent le compteur du site. Aucune mesure individuelle de ce {selected === 'panels' ? 'panneau' : 'composant'} ne peut être attribuée à partir de ces données.</p>}
        </>}
      </aside></div>{data && <p className="twin-source"><Database size={15} />PVDAQ 2107 · source {data.source.code} · version {data.source.version} · observations historiques. Une valeur manquante reste indisponible.</p>}
  </section>
}
