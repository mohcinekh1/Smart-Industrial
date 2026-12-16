import { useEffect, useState } from 'react'
import { RefreshCw, Wrench } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'
import { useInstallation } from '../../app/InstallationContext'
import { Badge } from '../../components/ui/Badge'
import { interventionStatuses, readInterventions, readWorkflowAccess, workflowError, type Intervention, type Permissions, type WorkflowPage } from '../../services/workflow'
import { ChooseInstallation, dateTime, Pagination, tone } from '../workflow/WorkflowUI'
import { InterventionDialog, PlanIntervention } from './MaintenanceDialogs'

function Workspace({ site }: { site: string }) {
  const [params, setParams] = useSearchParams(), selected = params.get('intervention'), alert = params.get('alert') ?? undefined, planning = params.get('plan') === '1' && alert
  const [status, setStatus] = useState(''), [index, setIndex] = useState(0), [refresh, setRefresh] = useState(0), [page, setPage] = useState<WorkflowPage<Intervention> | null>(null), [access, setAccess] = useState<Permissions | null>(null), [busy, setBusy] = useState(true), [error, setError] = useState('')
  useEffect(() => { const controller = new AbortController(); setBusy(true); setError(''); setPage(null); setAccess(null)
    Promise.all([readInterventions(site, status, index, alert, controller.signal), readWorkflowAccess(site, controller.signal)])
      .then(([value, permissions]) => { if (!controller.signal.aborted) { setPage(value); setAccess(permissions) } }).catch(cause => { if (!controller.signal.aborted) setError(workflowError(cause)) }).finally(() => { if (!controller.signal.aborted) setBusy(false) })
    return () => controller.abort()
  }, [site, status, index, alert, refresh])
  const reload = () => setRefresh(v => v + 1), close = () => setParams(alert ? { alert } : {})
  return <><div className="workflow-notice"><Wrench size={21} /><p><strong>Les interventions sont décidées et renseignées par les utilisateurs.</strong> Les analyses liées portent sur des mesures historiques. Le responsable planifie et valide ; le technicien affecté consigne son avancement.</p></div>
    {page && <div className="workflow-summary">{Object.entries(interventionStatuses).map(([s, label]) => <div key={s}><strong>{page.counts[s]}</strong><span>{label} · installation</span></div>)}</div>}
    <section className="panel workflow-panel"><div className="workflow-toolbar"><div><h2>Interventions {alert ? 'liées à l’alerte' : 'du site'}</h2><p>{access?.canManage ? 'Planification, affectation et validation sous votre responsabilité.' : 'Vous pouvez renseigner les interventions qui vous sont affectées.'}</p></div><label>Statut<select value={status} onChange={e => { setStatus(e.target.value); setIndex(0) }}><option value="">Tous les statuts</option>{Object.entries(interventionStatuses).map(([s, label]) => <option key={s} value={s}>{label}</option>)}</select></label><button className="workflow-secondary" disabled={busy} onClick={reload}><RefreshCw size={16} /> Actualiser</button></div>
      {alert && <div className="workflow-links"><Link className="text-button" to={`/alerts?alert=${alert}`}>Voir l’alerte d’origine</Link><button className="text-button" onClick={() => { setParams({}); setIndex(0) }}>Afficher toutes les interventions</button>{access?.canManage && <button className="text-button" onClick={() => setParams({ alert, plan: '1' })}>Planifier pour cette alerte</button>}</div>}
      {busy && <p role="status" className="workflow-empty">Lecture des interventions enregistrées…</p>}{error && <div role="alert" className="workflow-error">{error} <Link to="/connexion">Vérifier la connexion</Link></div>}
      {page && !page.items.length && <div className="workflow-empty"><h3>Aucune intervention pour ces critères</h3><p>Le responsable crée les interventions à partir des alertes examinées. Aucune intervention n’est générée automatiquement par l’IA.</p><Link className="text-button" to="/alerts">Examiner les alertes disponibles →</Link></div>}
      {page && !!page.items.length && <><div className="workflow-table-wrap"><table className="workflow-table"><thead><tr><th>Intervention</th><th>Personne affectée</th><th>Date prévue · UTC</th><th>Statut</th><th>Action</th></tr></thead><tbody>{page.items.map(i => <tr key={i.id}><td><strong>{i.title}</strong><small>Site observé · réf. {i.id.slice(0, 8)}</small></td><td>{i.assigneeName}</td><td>{dateTime(i.scheduledAt)}</td><td><Badge tone={tone(i.status)}>{interventionStatuses[i.status]}</Badge></td><td><button type="button" className="text-button" aria-label={`Ouvrir l’intervention ${i.title}`} onClick={() => setParams({ ...(alert ? { alert } : {}), intervention: i.id })}>Ouvrir →</button></td></tr>)}</tbody></table></div><Pagination page={page.page} size={page.size} total={page.total} busy={busy} change={setIndex} /></>}
    </section><p className="workflow-footnote">Une fin d’intervention est une déclaration validée par le responsable. Elle ne clôture pas automatiquement l’alerte et ne constitue pas une preuve de réparation physique.</p>
    {selected && <InterventionDialog key={`${site}/${selected}`} site={site} id={selected} close={close} changed={reload} />}{planning && !selected && <PlanIntervention key={`${site}/${alert}`} site={site} alert={planning} close={close} saved={id => { setParams({ alert: planning, intervention: id }); reload() }} />}</>
}
export function Maintenance() {
  const { installation, checking } = useInstallation()
  return <main id="main-content" className="dashboard workflow-page" tabIndex={-1}><div className="workflow-heading"><div><span className="workflow-eyebrow">ALERTE → INTERVENTION → COMPTE RENDU</span><h1>Maintenance solaire</h1><p>{installation ? installation.name : 'Organiser les actions humaines et conserver leur historique.'}</p></div><Link className="button button-primary" to="/alerts">Examiner les alertes</Link></div>{checking ? <p role="status">Vérification de l’installation…</p> : installation ? <Workspace key={installation.id} site={installation.id} /> : <ChooseInstallation />}</main>
}
