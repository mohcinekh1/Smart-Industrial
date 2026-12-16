import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { Badge } from '../../components/ui/Badge'
import { alertAction, alertStatuses, interventionStatuses, readAlert, workflowError, type AlertDetail } from '../../services/workflow'
import { dateTime, Timeline, tone, WorkflowDialog } from '../workflow/WorkflowUI'

export function AlertDialog({ site, id, zone, close, changed }: { site: string, id: string, zone: string, close: () => void, changed: () => void }) {
  const [detail, setDetail] = useState<AlertDetail | null>(null), [error, setError] = useState(''), [comment, setComment] = useState(''), [busy, setBusy] = useState(false), [attempt, setAttempt] = useState(0)
  const pending = useRef<AbortController | null>(null)
  useEffect(() => { const controller = new AbortController(); pending.current = controller; setDetail(null); setError('')
    readAlert(site, id, controller.signal).then(v => { if (!controller.signal.aborted) setDetail(v) }).catch(e => { if (!controller.signal.aborted) setError(workflowError(e)) })
    return () => { controller.abort(); pending.current?.abort() }
  }, [site, id, attempt])
  async function act(action: string) {
    if (!detail || busy) return; const controller = new AbortController(); pending.current = controller; setBusy(true); setError('')
    try { await alertAction(site, detail.alert, action, comment, controller.signal); const value = await readAlert(site, id, controller.signal); if (!controller.signal.aborted) { setDetail(value); setComment(''); changed() } }
    catch (e) { if (!controller.signal.aborted) { setError(workflowError(e)); setDetail(null); changed() } } finally { if (!controller.signal.aborted) setBusy(false) }
  }
  const a = detail?.alert, active = detail?.interventions.some(i => ['PLANNED', 'IN_PROGRESS'].includes(i.status))
  const value = (v: unknown, unit: string) => typeof v === 'number' && Number.isFinite(v) ? `${new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 1 }).format(v)} ${unit}` : '—'
  return <WorkflowDialog title="Fiche de l’alerte" close={close}>{error && <div className="workflow-error" role="alert">{error}<button type="button" className="text-button" onClick={() => setAttempt(v => v + 1)}>Actualiser la fiche</button></div>}{!detail && !error && <p role="status">Lecture de l’alerte…</p>}
    {detail && a && <><div className="workflow-detail-title"><div><h3>Sous-performance PVDAQ à examiner</h3><p>Compteur du site · réf. {a.id.slice(0, 8)} · version {a.version}</p></div><Badge tone={tone(a.status)}>{alertStatuses[a.status]}</Badge></div><dl className="workflow-meta"><div><dt>Fenêtre historique · heure du site</dt><dd>{dateTime(a.observedStart, zone)} — {dateTime(a.observedEnd, zone)}</dd></div><div><dt>Signalée par</dt><dd>{a.authorName} · {dateTime(a.createdAt)} UTC</dd></div><div><dt>Modèle de l’analyse d’origine</dt><dd>{a.modelId}</dd></div><div><dt>Nature de la revue</dt><dd>Signal statistique expérimental ; aucun panneau identifié comme défaillant.</dd></div></dl><div className="workflow-description">{a.creationComment}</div>
      <div className="workflow-result"><div><span>Puissance mesurée</span><strong>{value(detail.result.observedPowerKw, 'kW')}</strong></div><div><span>Référence attendue</span><strong>{value(detail.result.expectedPowerKw, 'kW')}</strong></div><div><span>Déficit moyen de la fenêtre</span><strong>{value(typeof detail.result.meanRelativePowerDeficit === 'number' ? detail.result.meanRelativePowerDeficit * 100 : null, '%')}</strong></div></div>
      <div className="workflow-links"><Link className="text-button" to={`/diagnostics?analysis=${a.analysisId}`}>Voir l’analyse IA conservée →</Link><Link className="text-button" to={`/maintenance?alert=${a.id}`}>Consulter les interventions liées →</Link></div>
      <section className="workflow-actions"><h3>Décision de suivi</h3><p>La prise en compte confirme la lecture. La clôture termine cette revue administrative ; elle ne prouve pas une réparation physique.</p><label>Commentaire de suivi<textarea required minLength={10} maxLength={3000} disabled={busy} value={comment} onChange={e => setComment(e.target.value)} placeholder="Décrivez la vérification ou la décision prise…" /></label><div className="workflow-action-buttons">
        {a.status === 'OPEN' && <button type="button" className="button button-primary" disabled={busy || comment.trim().length < 10} onClick={() => void act('ACKNOWLEDGE')}>Prendre en compte</button>}
        {detail.permissions.canManage && a.status !== 'CLOSED' && <><Link className="workflow-secondary" to={`/maintenance?alert=${a.id}&plan=1`}>Planifier une intervention</Link><button type="button" className="workflow-secondary" disabled={busy || active || comment.trim().length < 10} onClick={() => void act('CLOSE')}>Clôturer après examen</button></>}
        {detail.permissions.canManage && a.status === 'CLOSED' && <button type="button" className="button button-primary" disabled={busy || comment.trim().length < 10} onClick={() => void act('REOPEN')}>Rouvrir la revue</button>}
      </div>{active && <p className="workflow-footnote">Une intervention est active : la clôture de l’alerte reste bloquée.</p>}{!detail.permissions.canManage && <p className="workflow-footnote">Le responsable de maintenance peut planifier une intervention ou clôturer la revue.</p>}</section>
      {!!detail.interventions.length && <section><h3>Interventions associées</h3>{detail.interventions.map(i => <div className="workflow-linked" key={i.id}><div><strong>{i.title}</strong><p>{i.assigneeName} · {dateTime(i.scheduledAt)} UTC</p></div><Badge tone={tone(i.status)}>{interventionStatuses[i.status]}</Badge><Link className="text-button" to={`/maintenance?intervention=${i.id}`}>Ouvrir →</Link></div>)}{detail.moreInterventions && <p>Consultez Maintenance pour retrouver les interventions plus anciennes.</p>}</section>}
      <Timeline history={detail.history} /></>}
  </WorkflowDialog>
}
