import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { Activity, ArrowRight, BrainCircuit, Database, GitBranch, ShieldCheck, TrendingUp } from 'lucide-react'
import { useInstallation } from '../../app/InstallationContext'
import { readSolarEvidence, type SolarEvidence } from '../../services/solar-models'
import { Badge } from '../../components/ui/Badge'
import { DiagnosticsWorkspace } from './DiagnosticsWorkspace'
import { AnomalyEvidence, ClassificationPanel, ForecastPanel } from './SolarModelPanels'
import { AnalysisHistory, HISTORY_OPEN } from './AnalysisHistory'
import { isRecord } from '../../services/analysis-history'
import { useSearchParams } from 'react-router'
import './diagnostics.css'
const models = [
  { key: 'anomaly', number: '01', title: 'Détection des anomalies', purpose: 'Repérer les écarts de production', algorithm: 'Isolation Forest', source: 'PVDAQ 2107', icon: Activity },
  { key: 'classification', number: '02', title: 'Normal ou ombrage', purpose: 'Étudier une hypothèse de défaut', algorithm: 'Arbre de décision', source: 'PV Réunion', icon: GitBranch },
  { key: 'forecast', number: '03', title: 'Prévision de production', purpose: 'Anticiper le prochain quart d’heure', algorithm: 'Gradient Boosting', source: 'PVDAQ 2107', icon: TrendingUp },
] as const
type ModelKey = typeof models[number]['key']
function SolarWorkspace({ site, initialArchive }: { site: string, initialArchive: string | null }) {
  const [view, setView] = useState<'models' | 'history'>(initialArchive ? 'history' : 'models'), [archiveId, setArchiveId] = useState<string | null>(initialArchive)
  const [active, setActive] = useState<ModelKey>('anomaly'), [evidence, setEvidence] = useState<SolarEvidence | null>(null), [error, setError] = useState(false), [attempt, setAttempt] = useState(0)
  const tabs = useRef<(HTMLButtonElement | null)[]>([])
  useEffect(() => {
    const open = (event: Event) => { const detail = (event as CustomEvent<unknown>).detail
      if (isRecord(detail) && detail.site === site && typeof detail.id === 'string') { setArchiveId(detail.id); setView('history') }
    }
    window.addEventListener(HISTORY_OPEN, open)
    return () => window.removeEventListener(HISTORY_OPEN, open)
  }, [site])
  useEffect(() => { const controller = new AbortController(); setError(false)
    readSolarEvidence(site, controller.signal).then(value => { if (!controller.signal.aborted) setEvidence(value) }).catch(() => { if (!controller.signal.aborted) setError(true) })
    return () => controller.abort()
  }, [site, attempt])
  function navigateTabs(e: KeyboardEvent, index: number) {
    const next = e.key === 'ArrowRight' ? (index + 1) % 3 : e.key === 'ArrowLeft' ? (index + 2) % 3 : e.key === 'Home' ? 0 : e.key === 'End' ? 2 : null
    if (next !== null) { e.preventDefault(); setActive(models[next].key); tabs.current[next]?.focus() }
  }
  const navigation = <nav className="analysis-page-nav" aria-label="Espace de diagnostic"><button type="button" aria-pressed={view === 'models'} onClick={() => setView('models')}><BrainCircuit size={18} /> Nouvelle analyse</button><button type="button" aria-pressed={view === 'history'} onClick={() => { setArchiveId(null); setView('history') }}><Database size={18} /> Historique des analyses</button></nav>
  if (view === 'history') return <>{navigation}<AnalysisHistory site={site} initialId={archiveId} /></>
  return <>{navigation}<div className="solar-model-tabs" role="tablist" aria-label="Modèles IA solaires">{models.map(({ key, number, title, purpose, algorithm, source, icon: Icon }, index) => <button key={key} ref={node => { tabs.current[index] = node }} role="tab" id={`tab-${key}`} aria-selected={active === key} aria-controls={`model-${key}`} tabIndex={active === key ? 0 : -1} className={`solar-model-tab ${key} ${active === key ? 'active' : ''}`} onClick={() => setActive(key)} onKeyDown={e => navigateTabs(e, index)}>
    <div className="solar-model-tab-top"><span className="solar-model-icon"><Icon size={23} /></span><span className="solar-model-index">MODÈLE {number}</span>{active === key && <ArrowRight size={19} />}</div><h2>{title}</h2><p>{purpose}</p><div className="solar-model-tab-meta"><span>{algorithm}</span><small>{source}</small></div></button>)}</div>
    <div className="solar-lab-context"><Database size={18} /><p><strong>Sources et périmètres distincts.</strong> Les modèles 1 et 3 analysent PVDAQ. Le modèle 2 s’exécute sur l’expérience PV Réunion. Tous les résultats restent expérimentaux.</p></div>
    {error && <div role="alert" className="diagnostic-error">Les preuves et expériences des modèles sont indisponibles. Aucun score de performance n’est affiché sans réponse du service. <button className="text-button" onClick={() => setAttempt(v => v + 1)}>Réessayer</button></div>}
    {!evidence && !error && <div className="panel solar-loading" role="status">Vérification des artefacts et chargement des résultats scientifiques…</div>}
    {models.map(m => <div key={m.key} role="tabpanel" id={`model-${m.key}`} aria-labelledby={`tab-${m.key}`} hidden={active !== m.key} className="solar-model-content">
      {active === 'anomaly' && m.key === 'anomaly' && <><section className="panel"><div className="diagnostics-panel-heading"><div><span className="model-eyebrow">MODÈLE 01 · ANALYSE D’UNE FENÊTRE</span><h2>Examiner la production de l’installation</h2><p>Quatre quarts d’heure consécutifs · référence de puissance et détection d’écart</p></div><Badge tone="blue">Isolation Forest v2</Badge></div><DiagnosticsWorkspace /></section>{evidence && <AnomalyEvidence evidence={evidence.anomaly} />}</>}
      {active === 'classification' && m.key === 'classification' && evidence && <ClassificationPanel site={site} evidence={evidence.classification} />}
      {active === 'forecast' && m.key === 'forecast' && evidence && <ForecastPanel site={site} evidence={evidence.forecast} />}
    </div>)}
  </>
}
export function Diagnostics() {
  const { installation, checking } = useInstallation()
  const [params] = useSearchParams(), raw = params.get('analysis'), archive = raw && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(raw) ? raw : null
  return <main id="main-content" className="dashboard diagnostics-page solar-diagnostics" tabIndex={-1}>
    <div className="solar-page-heading"><div><span className="model-eyebrow">INTELLIGENCE SOLAIRE</span><h1>Diagnostic IA solaire</h1><p>Comprendre les écarts. Examiner les défauts. Anticiper la production.</p></div><span className="solar-lab-badge"><BrainCircuit size={18} /> Analyse et prévision</span></div>
    <div className="solar-intro"><span className="solar-intro-icon"><BrainCircuit size={30} /></span><div><h2>Trois modèles, trois lectures de la production</h2><p>Exécutez les analyses sur des observations historiques vérifiées et confrontez les résultats aux méthodes de référence.</p></div><span><ShieldCheck size={16} /> Sources traçables</span></div>
    {checking ? <p role="status">Vérification de l’installation…</p> : installation ? <SolarWorkspace key={`${installation.id}/${archive ?? ''}`} site={installation.id} initialArchive={archive} /> : <section className="panel"><DiagnosticsWorkspace /></section>}
    <footer className="solar-method-note"><ShieldCheck size={20} /><div><strong>Une aide à la décision, avec des limites visibles</strong><p>Un signal d’anomalie, une classe de défaut et une prévision répondent à des questions différentes. La confirmation d’une panne et la décision d’intervention restent humaines. Les prévisions concernent les quinze prochaines minutes de production.</p></div></footer>
  </main>
}
