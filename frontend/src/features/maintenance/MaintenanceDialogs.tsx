import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { Badge } from '../../components/ui/Badge'
import { createIntervention, interventionAction, interventionStatuses, readAlert, readAssignees, readIntervention, scheduledInstant, workflowError, type AlertDetail, type Assignees, type InterventionDetail } from '../../services/workflow'
import { dateTime, Timeline, tone, WorkflowDialog } from '../workflow/WorkflowUI'

export function PlanIntervention({ site, alert, close, saved }: { site: string, alert: string, close: () => void, saved: (id: string) => void }) {
  const [source, setSource] = useState<AlertDetail | null>(null), [people, setPeople] = useState<Assignees | null>(null), [title, setTitle] = useState(''), [description, setDescription] = useState(''), [assignee, setAssignee] = useState(''), [scheduled, setScheduled] = useState(''), [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const pending = useRef<AbortController | null>(null), request = useRef<{ body: string, key: string } | null>(null)
  useEffect(() => { const controller = new AbortController(); pending.current = controller
    Promise.all([readAlert(site, alert, controller.signal), readAssignees(site, controller.signal)]).then(([a, p]) => { if (!controller.signal.aborted) { setSource(a); setPeople(p) } }).catch(e => { if (!controller.signal.aborted) setError(workflowError(e)) })
    return () => { controller.abort(); pending.current?.abort() }
  }, [site, alert])
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); if (busy) return
    let scheduledAt: string
    try { scheduledAt = scheduledInstant(String(new FormData(e.currentTarget).get('scheduledAt') ?? '')) }
    catch { setError('Renseignez une date et une heure valides en UTC.'); return }
    const controller = new AbortController(); pending.current = controller; setBusy(true); setError('')
    try { const body = { alertId: alert, title: title.trim(), description: description.trim(), assigneeId: assignee, scheduledAt }, encoded = JSON.stringify(body)
      if (request.current?.body !== encoded) request.current = { body: encoded, key: crypto.randomUUID() }
      const value = await createIntervention(site, body, request.current.key, controller.signal); if (!controller.signal.aborted) saved(value.item.id)
    } catch (e) { if (!controller.signal.aborted) setError(workflowError(e)) } finally { if (!controller.signal.aborted) setBusy(false) }
  }
  const blocked = source?.alert.status === 'CLOSED' || source?.interventions.some(i => ['PLANNED', 'IN_PROGRESS'].includes(i.status))
  return <WorkflowDialog title="Planifier une intervention" close={close}>{error && <p className="workflow-error" role="alert">{error}</p>}{!source && !error && <p role="status">Vérification de l’alerte et des personnes autorisées…</p>}
    {source && people && <><div className="workflow-description">Alerte {alert.slice(0, 8)} · sous-performance du compteur du site. Précisez la vérification à mener sans attribuer de panne à un panneau non mesuré.</div>{blocked ? <p className="workflow-error">L’alerte est clôturée ou une intervention est déjà active. Consultez le suivi existant avant de planifier une nouvelle action.</p> : <form className="workflow-form" onSubmit={submit}>
      <label>Objet de l’intervention<input required minLength={5} maxLength={160} value={title} onChange={e => setTitle(e.target.value)} disabled={busy} /></label><label>Travail prévu<textarea required minLength={10} maxLength={3000} value={description} onChange={e => setDescription(e.target.value)} disabled={busy} /></label><div className="workflow-form-row"><label>Personne affectée<select required value={assignee} onChange={e => setAssignee(e.target.value)} disabled={busy}><option value="">Choisir une personne autorisée</option>{people.items.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label><label>Date et heure prévues · UTC<input type="datetime-local" name="scheduledAt" required min="2000-01-01T00:00" max="2099-12-31T23:59" value={scheduled} onChange={e => setScheduled(e.target.value)} disabled={busy} /></label></div>
      {people.hasMore && <p>Les 200 premières personnes sont proposées ; le catalogue complet nécessitera un filtre de recherche.</p>}{!people.items.length && <p className="workflow-error">Aucune personne active n’est affectée à cette installation.</p>}<button className="button button-primary" disabled={busy || !assignee || title.trim().length < 5 || description.trim().length < 10}>{busy ? 'Enregistrement…' : 'Enregistrer la planification'}</button>
    </form>}</>}
  </WorkflowDialog>
}
export function InterventionDialog({ site, id, close, changed }: { site: string, id: string, close: () => void, changed: () => void }) {
  const [detail, setDetail] = useState<InterventionDetail | null>(null), [comment, setComment] = useState(''), [error, setError] = useState(''), [busy, setBusy] = useState(false), [attempt, setAttempt] = useState(0), pending = useRef<AbortController | null>(null)
  useEffect(() => { const controller = new AbortController(); pending.current = controller; setDetail(null); setError('')
    readIntervention(site, id, controller.signal).then(v => { if (!controller.signal.aborted) setDetail(v) }).catch(e => { if (!controller.signal.aborted) setError(workflowError(e)) })
    return () => { controller.abort(); pending.current?.abort() }
  }, [site, id, attempt])
  async function act(action: string) {
    if (!detail || busy) return; const controller = new AbortController(); pending.current = controller; setBusy(true); setError('')
    try { await interventionAction(site, detail.intervention, action, comment, controller.signal); const value = await readIntervention(site, id, controller.signal); if (!controller.signal.aborted) { setDetail(value); setComment(''); changed() } }
    catch (e) { if (!controller.signal.aborted) { setError(workflowError(e)); setDetail(null); changed() } } finally { if (!controller.signal.aborted) setBusy(false) }
  }
  const i = detail?.intervention, manager = detail?.permissions.canManage, canWork = manager || detail?.permissions.userId === i?.assigneeId
  return <WorkflowDialog title="Fiche de l’intervention" close={close}>{error && <div className="workflow-error" role="alert">{error}<button className="text-button" onClick={() => setAttempt(v => v + 1)}>Actualiser la fiche</button></div>}{!detail && !error && <p role="status">Lecture de l’intervention…</p>}
    {detail && i && <><div className="workflow-detail-title"><div><h3>{i.title}</h3><p>Périmètre du compteur PVDAQ · réf. {i.id.slice(0, 8)} · version {i.version}</p></div><Badge tone={tone(i.status)}>{interventionStatuses[i.status]}</Badge></div><dl className="workflow-meta"><div><dt>Personne affectée</dt><dd>{i.assigneeName}</dd></div><div><dt>Date prévue</dt><dd>{dateTime(i.scheduledAt)} UTC</dd></div><div><dt>Créée le</dt><dd>{dateTime(i.createdAt)} UTC</dd></div><div><dt>Dernière action</dt><dd>{dateTime(i.updatedAt)} UTC</dd></div></dl><h3>Travail prévu</h3><p className="workflow-description">{i.description}</p><Link className="text-button" to={`/alerts?alert=${i.alertId}`}>Voir l’alerte et l’analyse d’origine →</Link>
      <section className="workflow-actions"><h3>Avancement et compte rendu</h3>{i.report ? <div className="workflow-description">{i.report}</div> : <p>Aucun compte rendu n’a encore été enregistré.</p>}
        {manager && i.report && i.status === 'IN_PROGRESS' && <p className="workflow-footnote">La validation conserve ce compte rendu. Votre commentaire de validation sera ajouté séparément à l’historique.</p>}
        {canWork && ['PLANNED', 'IN_PROGRESS'].includes(i.status) ? <><label>Commentaire ou compte rendu<textarea value={comment} minLength={10} maxLength={3000} disabled={busy} onChange={e => setComment(e.target.value)} placeholder="Décrivez l’action réalisée ou le résultat constaté…" /></label><div className="workflow-action-buttons">
          {i.status === 'PLANNED' && <button className="button button-primary" disabled={busy || comment.trim().length < 10} onClick={() => void act('START')}>Démarrer l’intervention</button>}
          {i.status === 'IN_PROGRESS' && <><button className="button button-primary" disabled={busy || comment.trim().length < 10} onClick={() => void act('REPORT')}>Enregistrer le compte rendu</button>{manager && <button className="workflow-secondary" disabled={busy || comment.trim().length < 10} onClick={() => void act('COMPLETE')}>Valider la fin de l’intervention</button>}</>}
          {manager && <button className="workflow-secondary" disabled={busy || comment.trim().length < 10} onClick={() => void act('CANCEL')}>Annuler l’intervention</button>}
        </div><p className="workflow-footnote">Le responsable valide la fin. L’alerte conserve son propre statut de revue.</p></> : <p>{['COMPLETED', 'CANCELLED'].includes(i.status) ? 'Le suivi de cette intervention est terminé ; son historique est conservé.' : 'Seuls la personne affectée et le responsable peuvent renseigner cet avancement.'}</p>}
      </section><Timeline history={detail.history} /></>}
  </WorkflowDialog>
}
