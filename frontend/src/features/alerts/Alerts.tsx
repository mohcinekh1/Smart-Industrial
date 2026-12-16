import { useEffect, useState } from 'react'
import { Bell, RefreshCw } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'
import { useInstallation } from '../../app/InstallationContext'
import { Badge } from '../../components/ui/Badge'
import { alertStatuses, readAlerts, readWorkflowAccess, workflowError, type Alert, type Permissions, type WorkflowPage } from '../../services/workflow'
import { ChooseInstallation, dateTime, Pagination, tone, WorkflowNotice } from '../workflow/WorkflowUI'
import { AlertDialog } from './AlertDialog'

function Workspace({ site, zone }: { site: string, zone: string }) {
  const [params, setParams] = useSearchParams(), selected = params.get('alert')
  const [status, setStatus] = useState(''), [index, setIndex] = useState(0), [refresh, setRefresh] = useState(0)
  const [page, setPage] = useState<WorkflowPage<Alert> | null>(null), [access, setAccess] = useState<Permissions | null>(null), [error, setError] = useState(''), [busy, setBusy] = useState(true)
  useEffect(() => {
    const controller = new AbortController(); setBusy(true); setError(''); setPage(null); setAccess(null)
    Promise.all([readAlerts(site, status, index, controller.signal), readWorkflowAccess(site, controller.signal)])
      .then(([result, permissions]) => { if (!controller.signal.aborted) { setPage(result); setAccess(permissions) } })
      .catch(cause => { if (!controller.signal.aborted) setError(workflowError(cause)) }).finally(() => { if (!controller.signal.aborted) setBusy(false) })
    return () => controller.abort()
  }, [site, status, index, refresh])
  const reload = () => setRefresh(v => v + 1)
  return <><WorkflowNotice />{page && <div className="workflow-summary" aria-label="Bilan des alertes"><div><strong>{Object.values(page.counts).reduce((a, b) => a + b, 0)}</strong><span>Alertes d’examen</span></div>{Object.entries(alertStatuses).map(([s, label]) => <div key={s}><strong>{page.counts[s]}</strong><span>{label}</span></div>)}</div>}
    <section className="panel workflow-panel"><div className="workflow-toolbar"><div><h2><Bell size={21} /> Centre des alertes</h2><p>Chaque alerte conserve une analyse et l’historique des décisions humaines.</p></div><label>Statut<select value={status} onChange={e => { setStatus(e.target.value); setIndex(0) }}><option value="">Tous les statuts</option>{Object.entries(alertStatuses).map(([s, label]) => <option key={s} value={s}>{label}</option>)}</select></label><button type="button" className="workflow-secondary" disabled={busy} onClick={reload}><RefreshCw size={16} /> Actualiser</button></div>
      {busy && <p role="status" className="workflow-empty">Lecture des alertes enregistrées…</p>}{error && <div role="alert" className="workflow-error">{error} <Link to="/connexion">Vérifier la connexion</Link></div>}
      {page && !page.items.length && <div className="workflow-empty"><h3>Aucune alerte pour ces critères</h3><p>Depuis une analyse signalée du modèle 1, ouvrez son archive puis créez une alerte d’examen. Une prévision ou une abstention ne devient pas une alerte.</p><Link to="/diagnostics" className="text-button">Ouvrir le Diagnostic IA</Link></div>}
      {page && !!page.items.length && <><div className="workflow-table-wrap"><table className="workflow-table"><thead><tr><th>Alerte et origine</th><th>Fenêtre étudiée · heure du site</th><th>Création · UTC</th><th>Statut de suivi</th><th>Action</th></tr></thead><tbody>{page.items.map(a => <tr key={a.id}><td><strong>Sous-performance à examiner</strong><small>PVDAQ 2107 · compteur du site · réf. {a.id.slice(0, 8)}</small></td><td>{dateTime(a.observedStart, zone)}<small>au {dateTime(a.observedEnd, zone)}</small></td><td>{dateTime(a.createdAt)}<small>{a.authorName}</small></td><td><Badge tone={tone(a.status)}>{alertStatuses[a.status]}</Badge></td><td><button type="button" className="text-button" onClick={() => setParams({ alert: a.id })} aria-label={`Consulter l’alerte ${a.id.slice(0, 8)}`}>Examiner →</button></td></tr>)}</tbody></table></div><Pagination page={page.page} size={page.size} total={page.total} busy={busy} change={setIndex} /></>}
    </section><p className="workflow-footnote">{access?.canManage ? 'Rôle responsable : vous pouvez organiser une intervention et clôturer une revue après commentaire.' : 'Les utilisateurs du site peuvent créer et acquitter une alerte ; la planification et la clôture appartiennent au responsable.'} Les fenêtres différentes restent des revues distinctes.</p>
    {selected && <AlertDialog key={`${site}/${selected}`} site={site} id={selected} zone={zone} close={() => setParams({})} changed={reload} />}</>
}
export function Alerts() {
  const { installation, checking } = useInstallation()
  return <main id="main-content" className="dashboard workflow-page" tabIndex={-1}><div className="workflow-heading"><div><span className="workflow-eyebrow">DIAGNOSTIC → EXAMEN HUMAIN</span><h1>Alertes solaires</h1><p>{installation ? `${installation.name} · signalements reliés aux analyses IA archivées` : 'Retrouver, examiner et suivre les signalements de votre installation.'}</p></div><Link className="button button-primary" to="/diagnostics">Consulter les analyses IA</Link></div>{checking ? <p role="status">Vérification de l’installation…</p> : installation ? <Workspace key={installation.id} site={installation.id} zone={installation.timeZone} /> : <ChooseInstallation />}</main>
}
