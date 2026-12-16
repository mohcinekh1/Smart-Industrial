import { useEffect, useRef, type ReactNode } from 'react'
import { Clock3, ShieldAlert, X } from 'lucide-react'
import { Link } from 'react-router'
import { Badge, type Tone } from '../../components/ui/Badge'
import type { EventHistory } from '../../services/workflow'
import './workflow.css'

export const actionNames: Record<string, string> = { ALERT_CREATED: 'Alerte créée pour examen', ACKNOWLEDGE: 'Prise en compte', CLOSE: 'Clôture après examen', REOPEN: 'Réouverture', INTERVENTION_CREATED: 'Intervention planifiée', START: 'Intervention démarrée', REPORT: 'Compte rendu renseigné', COMPLETE: 'Fin validée par le responsable', CANCEL: 'Intervention annulée' }
export const dateTime = (at: string, zone = 'UTC') => new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'short', timeZone: zone }).format(Date.parse(at))
export const tone = (status: string): Tone => status === 'CLOSED' || status === 'COMPLETED' ? 'green' : status === 'ACKNOWLEDGED' || status === 'IN_PROGRESS' ? 'blue' : status === 'CANCELLED' ? 'neutral' : 'amber'
export function WorkflowDialog({ title, children, close, eyebrow = 'SUIVI OPÉRATIONNEL · SOLAIRE' }: { title: string, children: ReactNode, close: () => void, eyebrow?: string }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => { const element = ref.current; element?.showModal(); return () => element?.close() }, [])
  return <dialog ref={ref} className="workflow-dialog" aria-labelledby="workflow-dialog-title" onCancel={close}><header><div><span className="workflow-eyebrow">{eyebrow}</span><h2 id="workflow-dialog-title">{title}</h2></div><button type="button" className="workflow-close" aria-label="Fermer la fiche" onClick={close} autoFocus><X /></button></header>{children}</dialog>
}
export function Timeline({ history }: { history: EventHistory }) {
  return <section className="workflow-timeline"><h3><Clock3 size={19} /> Historique des actions</h3><ol>{history.items.map(e => <li key={e.id}><div><strong>{actionNames[e.action] ?? e.action}</strong><time dateTime={e.occurredAt}>{dateTime(e.occurredAt)} UTC</time></div><small>{e.actorName} · version {e.version}</small><p>{e.comment}</p></li>)}</ol>{history.hasMore && <p>Les 100 dernières actions sont affichées.</p>}</section>
}
export function WorkflowNotice() { return <div className="workflow-notice"><ShieldAlert size={20} /><p><strong>Signalement à examiner sur des observations historiques.</strong> L’IA ne confirme pas une panne. Prendre en compte une alerte ou terminer une intervention ne démontre pas un retour physique à la normale.</p><Badge tone="amber">Revue humaine</Badge></div> }
export function ChooseInstallation() { return <section className="panel workflow-empty"><h2>Sélectionnez une installation autorisée</h2><p>Connectez-vous pour consulter et suivre les événements de votre site.</p><Link className="button button-primary" to="/connexion">Choisir mon installation</Link></section> }
export function Pagination({ page, size, total, busy, change }: { page: number, size: number, total: number, busy: boolean, change: (page: number) => void }) {
  return <nav className="workflow-pagination" aria-label="Pagination"><button type="button" disabled={page === 0 || busy} onClick={() => change(page - 1)}>Précédent</button><span>Page {page + 1} · {total} résultat{total !== 1 ? 's' : ''}</span><button type="button" disabled={(page + 1) * size >= total || busy} onClick={() => change(page + 1)}>Suivant</button></nav>
}
