import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ArrowLeft, Printer, RefreshCw } from 'lucide-react'
import { useInstallation } from '../../app/InstallationContext'
import { InstallationReadError } from '../../services/installations'
import { formatDate } from '../../shared/format'
import { PVDAQ_DAYS } from '../dashboard/pvdaq-connected-data'
import { loadSupervisionReport, type SupervisionReport } from './supervision-report'
import { ReportDocument } from './ReportDocument'
import './reports.css'

function failureMessage(cause: unknown) {
  if (cause instanceof InstallationReadError) {
    if (cause.kind === 'unauthenticated') return 'Votre session a expiré. Reconnectez-vous pour consulter et imprimer le rapport.'
    if (cause.kind === 'forbidden') return 'Vous ne disposez plus de l’accès à cette installation. Le rapport ne peut pas être produit.'
    if (cause.kind === 'network' || cause.kind === 'server') return 'La lecture des mesures est indisponible. Réessayez lorsque le service est rétabli.'
  }
  return cause instanceof Error ? cause.message : 'Les données ne permettent pas de produire ce rapport.'
}

function ReportWorkspace({ site }: { site: string }) {
  const [params, setParams] = useSearchParams()
  const first = params.get('from') ?? '2024-10-21'
  const last = params.get('to') ?? first
  const key = `${site}/${first}/${last}`
  const [request, setRequest] = useState({ revision: 0, print: false })
  const [loaded, setLoaded] = useState<{ key: string, report: SupervisionReport, print: boolean } | null>(null)
  const [error, setError] = useState<{ key: string, message: string } | null>(null)
  const report = loaded?.key === key ? loaded.report : null
  const message = error?.key === key ? error.message : null
  useEffect(() => {
    const controller = new AbortController()
    loadSupervisionReport(site, first, last, controller.signal).then(value => {
      if (!controller.signal.aborted) setLoaded({ key, report: value, print: request.print })
    }).catch((cause: unknown) => {
      if (!controller.signal.aborted) { setLoaded(null); setError({ key, message: failureMessage(cause) }) }
    })
    return () => controller.abort()
  }, [site, first, last, key, request])
  useEffect(() => {
    if (!loaded?.print || loaded.key !== key) return
    let cancelled = false
    let frame = 0
    document.fonts.ready.then(() => {
      if (cancelled) return
      frame = requestAnimationFrame(() => {
        if (cancelled) return
        window.print()
        setLoaded(current => current === loaded ? { ...current, print: false } : current)
      })
    })
    return () => { cancelled = true; cancelAnimationFrame(frame) }
  }, [loaded, key])
  function refresh(print: boolean) { setLoaded(null); setError(null); setRequest(current => ({ revision: current.revision + 1, print })) }
  function changeRange(field: 'from' | 'to', value: string) {
    setLoaded(null); setError(null); setRequest(current => ({ revision: current.revision + 1, print: false }))
    setParams({ from: field === 'from' ? value : first, to: field === 'to' ? value : last })
  }
  return <>
    <div className="report-toolbar report-no-print"><div className="report-range">
      <label className="inline-field"><span>Du</span><select aria-label="Début du rapport" value={first} onChange={event => changeRange('from', event.target.value)}>{PVDAQ_DAYS.map(day => <option key={day} value={day}>{formatDate(day)}</option>)}</select></label>
      <label className="inline-field"><span>Au</span><select aria-label="Fin du rapport" value={last} onChange={event => changeRange('to', event.target.value)}>{PVDAQ_DAYS.map(day => <option key={day} value={day}>{formatDate(day)}</option>)}</select></label>
    </div><div className="report-actions"><button className="button" disabled={!report && !message} onClick={() => refresh(false)}><RefreshCw size={16} />Actualiser</button>
      <button className="button button-primary" disabled={!report} onClick={() => refresh(true)}><Printer size={17} />Actualiser et imprimer / PDF</button></div></div>
    <p className="report-help report-no-print">Données historiques du 20 au 22 octobre 2024. L’impression relit les mesures et vérifie vos accès. Dans la fenêtre d’impression, choisir « Enregistrer au format PDF ».</p>
    {message && <section className="panel screen-state report-no-print" role="alert"><h2>Rapport indisponible</h2><p>{message}</p><Link className="button" to="/connexion">Vérifier la connexion</Link></section>}
    {!report && !message && <section className="panel screen-state report-no-print" role="status">Lecture des mesures et préparation du rapport…</section>}
    {report && <ReportDocument report={report} />}
  </>
}

export function SupervisionReportPage() {
  const { installation, checking } = useInstallation()
  return <main id="main-content" className="dashboard supervision-page" tabIndex={-1}>
    <div className="page-heading report-no-print"><div><h1>Rapport de supervision</h1><p>Un bilan traçable de la production et de la qualité des mesures.</p></div><Link className="button" to="/dashboard/connected"><ArrowLeft size={16} />Dashboard</Link></div>
    {checking ? <section className="panel screen-state report-no-print" role="status">Vérification de l’installation…</section>
      : !installation ? <section className="panel screen-state report-no-print"><h2>Aucune installation sélectionnée</h2><Link className="button button-primary" to="/connexion">Se connecter et choisir</Link></section>
        : installation.code !== 'pvdaq-2107-2024-public' ? <section className="panel screen-state report-no-print"><h2>Rapport non disponible pour cette installation</h2><p>Ce bilan couvre uniquement l’extrait PVDAQ 2107 qualifié.</p></section>
          : <ReportWorkspace key={installation.id} site={installation.id} />}
    <p className="report-print-unavailable">Aucun rapport chargé. Revenir à l’application et charger une période autorisée avant l’impression.</p>
  </main>
}
