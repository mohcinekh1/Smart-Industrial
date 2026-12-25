import { lazy, Suspense, useState } from 'react'
import { CircleHelp, Database, Info, LoaderCircle, RotateCcw, Sun } from 'lucide-react'

import { Badge } from '../../components/ui/Badge'
import { solarComponents, type SolarComponentId } from './solar-components'

import './simulation.css'

import { SolarCalculator } from './SolarCalculator'
import { PanelWorkshop } from './PanelWorkshop'
import type { PanelEffects } from '../../services/panel-simulation'
import { panelIds } from '../../services/panel-simulation'
import { useSearchParams } from 'react-router'

const SolarScene = lazy(() => import('./SolarScene'))

export function Simulation() {
  const [selected, setSelected] = useState<SolarComponentId>('panels')
  const [viewVersion, setViewVersion] = useState(0)
  const [search, setSearch] = useSearchParams()
  const workshop = search.get('mode') === 'panels'
  const [effects, setEffects] = useState<PanelEffects>({ shadedPanelId: null, shadingPercent: 0, disconnectedPanelId: null })
  const item = solarComponents.find(component => component.id === selected) ?? solarComponents[0]

  return <main id="main-content" className="dashboard simulation-page" tabIndex={-1}>
    <div className="page-heading"><div><h1>Simulation solaire</h1>
      <p>Comparez les conditions météo ou calculez l’effet d’un panneau ombragé et déconnecté.</p></div></div>
    <div className="demo-banner simulation-banner" role="note"><Info size={18} />
      <p><strong>Calcul expérimental</strong><span> — {workshop ? 'atelier pédagogique de neuf panneaux, câblage distinct du site PVDAQ.' : 'conditions choisies, profil agrégé et hypothèses explicites.'}</span></p>
      <Badge tone="blue">{workshop ? 'Atelier pédagogique' : 'PVDAQ 2107'}</Badge>
    </div>
    <nav className="simulation-mode-switch" aria-label="Choisir le calcul"><button aria-pressed={!workshop} onClick={() => setSearch({})}>Centrale PVDAQ · météo</button><button aria-pressed={workshop} onClick={() => setSearch({ mode: 'panels' })}>Atelier 9 panneaux · ombrage et déconnexion</button></nav>
    {workshop ? <PanelWorkshop onEffectsChange={setEffects} /> : <SolarCalculator />}
    <div className="simulation-layout">
      <section className="panel simulation-viewer" aria-labelledby="solar-view-heading">
        <div className="simulation-view-heading"><div><h2 id="solar-view-heading">{workshop ? 'Atelier : repérage des neuf panneaux' : 'Centrale photovoltaïque illustrative'}</h2>
          <p>{workshop ? 'Une rangée = une chaîne S1, S2 ou S3. La scène représente les paramètres courants ; relancez le calcul après une modification.' : 'Une vue simplifiée pour repérer les principaux composants.'}</p></div>
          <span className="simulation-view-label"><Sun size={15} /> Vue 3D · {workshop ? 'Atelier' : 'Illustration'}</span>
        </div>
        <div className="scene-wrap">
          <Suspense fallback={<div className="scene-fallback" role="status"><LoaderCircle size={20} /> Chargement de la vue 3D…</div>}>
            <SolarScene key={viewVersion} selected={selected} onSelect={setSelected} effects={workshop ? effects : null} />
          </Suspense>
        </div>
        <div className="simulation-view-footer"><p>Faites glisser pour tourner la vue · molette ou pincement pour zoomer</p>
          <button className="text-button" onClick={() => setViewVersion(value => value + 1)}><RotateCcw size={15} />Réinitialiser la vue</button></div>
        {workshop && <div className="scene-panel-map" aria-label="Repérage des panneaux par chaîne">{panelIds.map((id, i) => <span className={`scene-panel-label ${effects.disconnectedPanelId === id ? 'is-disconnected' : ''}`} key={id}>{id} · S{Math.floor(i / 3) + 1}</span>)}</div>}
      </section>

      <aside className="simulation-aside" aria-label="Choix et détail du composant">
        <section className="panel simulation-components"><div className="simulation-panel-heading"><h2>Composants</h2>
          <p>Sélectionnez un élément pour découvrir son rôle.</p></div>
          <div className="simulation-options" role="group" aria-label="Choisir un composant">
            {solarComponents.map(component => <button key={component.id} className="simulation-option"
              aria-pressed={selected === component.id} onClick={() => setSelected(component.id)}>
              <span className="simulation-option-icon"><component.icon size={18} /></span>
              <span><strong>{component.name}</strong><small>{component.kind}</small></span>
            </button>)}
          </div>
        </section>
        <section className="panel simulation-detail" aria-live="polite"><p className="simulation-detail-label">COMPOSANT SÉLECTIONNÉ</p>
          <h2>{item.name}</h2><p>{item.description}</p><div className="simulation-detail-rule" />
          <strong>Mesures possibles</strong><p>{item.measures}</p>
          <p className="simulation-unavailable">Aucune mesure réelle n’est reliée à cette scène.</p>
        </section>
      </aside>
    </div>
    <div className="simulation-notice"><CircleHelp size={19} /><p>{workshop ? 'Gris : chaîne ouverte · rouge : panneau déconnecté · assombrissement : atténuation choisie. Les résultats utilisent l’atténuation choisie ; la scène ne calcule pas une surface d’ombre.' : 'Le profil agrégé PVDAQ ne fournit pas le câblage par panneau. Utilisez l’atelier séparé pour étudier un circuit explicite et ses effets numériques.'}</p></div>
    <footer className="dashboard-footer"><span><Database size={13} />{workshop ? 'Atelier électrique pédagogique · 9 panneaux' : 'Profil agrégé PVDAQ · scénarios météo choisis'}</span>
      <span><CircleHelp size={13} />Simulation expérimentale · scène illustrative</span></footer>
  </main>
}
