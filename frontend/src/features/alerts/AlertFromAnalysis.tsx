import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { BellPlus } from 'lucide-react'
import type { AnalysisDetail } from '../../services/analysis-history'
import { canRaiseAlert, createAlert, workflowError } from '../../services/workflow'
import '../workflow/workflow.css'

export function AlertFromAnalysis({ detail, site }: { detail: AnalysisDetail, site: string }) {
  const [comment, setComment] = useState(''), [busy, setBusy] = useState(false), [error, setError] = useState(''), [saved, setSaved] = useState<{ id: string, existing: boolean } | null>(null)
  const pending = useRef<AbortController | null>(null)
  useEffect(() => () => pending.current?.abort(), [])
  if (!canRaiseAlert(detail)) return null
  async function submit(e: FormEvent) {
    e.preventDefault(); const controller = new AbortController(); pending.current?.abort(); pending.current = controller; setBusy(true); setError('')
    try { const result = await createAlert(site, detail.analysis.id, comment, controller.signal); if (!controller.signal.aborted) setSaved({ id: result.item.id, existing: result.alreadyExists }) }
    catch (cause) { if (!controller.signal.aborted) setError(workflowError(cause)) } finally { if (!controller.signal.aborted) setBusy(false) }
  }
  return <section className="alert-from-analysis"><h3><BellPlus size={19} /> Signaler cette sous-performance pour examen</h3><p>Une alerte conserve le lien vers cette analyse. Elle concerne le compteur du site et ne confirme pas une panne de panneau.</p>
    {saved ? <div role="status" className="workflow-success">{saved.existing ? 'Une alerte existe déjà pour cette fenêtre et cette version du modèle.' : 'L’alerte d’examen est enregistrée.'}<Link className="text-button" to={`/alerts?alert=${saved.id}`}>Ouvrir l’alerte et son suivi</Link></div>
      : <form onSubmit={submit}><label>Motif de l’examen<textarea required minLength={10} maxLength={2000} value={comment} onChange={e => setComment(e.target.value)} disabled={busy} placeholder="Expliquez ce qui doit être vérifié sur cette fenêtre…" /></label><button className="button button-primary" disabled={busy || comment.trim().length < 10}>{busy ? 'Enregistrement…' : 'Créer une alerte d’examen'}</button></form>}
    {error && <p className="workflow-error" role="alert">{error}</p>}</section>
}
