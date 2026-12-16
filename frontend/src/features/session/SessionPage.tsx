import { useEffect, useState, type FormEvent } from 'react'
import { ArrowRight, Building2, ChartNoAxesCombined, Check, LogOut, ShieldCheck, Sun, Wrench } from 'lucide-react'
import { useNavigate } from 'react-router'
import { login, logout, SessionError } from '../../services/session'
import { InstallationReadError, readInstallations, type InstallationPage } from '../../services/installations'
import { useInstallation } from '../../app/InstallationContext'
import { useSession } from '../../app/SessionContext'
import './session.css'

function messageFor(error: unknown) {
  if (error instanceof SessionError || error instanceof InstallationReadError) {
    if (error.kind === 'unauthenticated') return 'Adresse e-mail ou mot de passe incorrect.'
    if (error.kind === 'forbidden') return 'Votre accès a été refusé. Reconnectez-vous pour réessayer.'
    if (error.kind === 'rate_limited') return 'Trop de tentatives. Patientez avant de réessayer.'
    if (error.kind === 'network') return 'La plateforme est inaccessible. Vérifiez la connexion au serveur.'
  }
  return 'La demande n’a pas pu être traitée. Réessayez dans un instant.'
}

export function SessionPage() {
  const { status, profile, refresh, clear } = useSession()
  const { installation, choose } = useInstallation()
  const navigate = useNavigate()
  const [username, setUsername] = useState(''), [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false), [error, setError] = useState('')
  const [page, setPage] = useState<InstallationPage | null>(null), [attempt, setAttempt] = useState(0)
  useEffect(() => {
    if (status !== 'signed_in') { setPage(null); return }
    const controller = new AbortController(); setError('')
    readInstallations({ signal: controller.signal }).then(value => {
      if (controller.signal.aborted) return
      setPage(value)
      if (profile?.administrator && value.items.length === 0) navigate('/administration', { replace: true })
      else if (value.items.length === 1 && value.page === 0) {
        choose(value.items[0]); navigate('/dashboard/connected', { replace: true })
      }
    }).catch(cause => { if (!controller.signal.aborted) setError(messageFor(cause)) })
    return () => controller.abort()
  }, [status, profile?.userId, attempt])
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (busy) return
    setBusy(true); setError('')
    try { await login(username.trim(), password); setPassword(''); await refresh() }
    catch (cause) { setPassword(''); setError(messageFor(cause)) }
    finally { setBusy(false) }
  }
  async function signOut() { setBusy(true); setError(''); try { await logout(); clear() } catch (e) { setError(messageFor(e)) } finally { setBusy(false) } }
  async function changePage(index: number) { setBusy(true); setError(''); try { const value = await readInstallations({ page: index }); setPage(value) } catch (e) { setError(messageFor(e)) } finally { setBusy(false) } }
  return <main className="session-page session-landing">
    <section className="session-intro" aria-label="Présentation de la plateforme"><div className="session-landing-brand"><ChartNoAxesCombined size={35} /><div><strong>SIIP</strong><span>Smart Industrial Intelligence Platform</span></div></div>
      <span className="session-kicker"><Sun size={17} /> SUPERVISION PHOTOVOLTAÏQUE</span>
      <h1>Comprendre la production.<br /><em>Agir avec précision.</em></h1>
      <p>Un espace commun pour suivre vos installations solaires, analyser leur production et organiser la maintenance.</p>
      <div className="session-benefits"><div><ChartNoAxesCombined size={23} /><span><strong>Suivi de la production</strong><small>Mesures, performances et qualité des données.</small></span></div><div><ShieldCheck size={23} /><span><strong>Diagnostic assisté par IA</strong><small>Analyses, prévisions et historique des résultats.</small></span></div><div><Wrench size={23} /><span><strong>Maintenance coordonnée</strong><small>Alertes, interventions et comptes rendus.</small></span></div></div>
      <p className="session-intro-footer"><Check size={16} /> Accès personnel · permissions par installation</p>
    </section>
    <div className="session-login-area"><section className="session-card" aria-labelledby="session-heading"><div className="session-icon"><ShieldCheck size={24} /></div>
      <h2 id="session-heading">{status === 'signed_in' ? 'Choisir votre installation' : 'Bienvenue sur SIIP'}</h2>
      <p className="session-subtitle">{status === 'signed_in' ? `Bonjour ${profile?.displayName ?? ''}, ouvrez votre espace de travail.` : 'Connectez-vous pour accéder à votre espace de travail.'}</p>
      {error && <p className="session-error" role="alert">{error}</p>}
      {status === 'checking' && <p className="session-status" role="status">Vérification de votre session…</p>}
      {status === 'unavailable' && <div className="session-status" role="alert"><p>Le serveur ne répond pas pour le moment.</p><button className="session-primary" onClick={() => void refresh()}>Réessayer</button></div>}
      {status === 'signed_out' && <form onSubmit={submit} className="session-form"><label htmlFor="session-email">Adresse e-mail</label><input id="session-email" type="email" autoComplete="username" placeholder="nom@entreprise.fr" required disabled={busy} value={username} onChange={e => setUsername(e.target.value)} /><label htmlFor="session-password">Mot de passe</label><input id="session-password" type="password" autoComplete="current-password" required disabled={busy} value={password} onChange={e => setPassword(e.target.value)} /><button className="session-primary" type="submit" disabled={busy}>{busy ? 'Connexion en cours…' : 'Se connecter'}<ArrowRight size={18} /></button></form>}
      {status === 'signed_in' && <div className="session-sites">{!page && !error && <p role="status">Chargement de vos installations…</p>}{!page && error && <button className="session-primary" onClick={() => setAttempt(v => v + 1)}>Actualiser les installations</button>}
        {page && !page.items.length && !profile?.administrator && <p className="session-empty">Aucune installation ne vous est attribuée. Contactez votre administrateur.</p>}
        {page && page.items.length > 0 && <><label htmlFor="installation-choice">Installation</label><select id="installation-choice" value={page.items.some(i => i.id === installation?.id) ? installation!.id : ''} onChange={e => choose(page.items.find(i => i.id === e.target.value) ?? null)}><option value="">Sélectionnez une installation</option>{page.items.map(i => <option key={i.id} value={i.id}>{i.name}</option>)}</select><button className="session-primary" disabled={!installation} onClick={() => navigate('/dashboard/connected')}><Building2 size={18} /> Ouvrir mon espace</button></>}
        {profile?.administrator && <button className="session-secondary" onClick={() => navigate('/administration')}>Administration des comptes</button>}
        {page && (page.page > 0 || page.items.length === page.size) && <div className="session-pagination"><button disabled={busy || page.page === 0} onClick={() => void changePage(page.page - 1)}>Précédent</button><span>Page {page.page + 1}</span><button disabled={busy || page.items.length < page.size} onClick={() => void changePage(page.page + 1)}>Suivant</button></div>}
        <button className="session-secondary" disabled={busy} onClick={() => void signOut()}><LogOut size={17} /> Se déconnecter</button>
      </div>}
      <p className="session-access-note">Votre compte est créé par l’administrateur de votre organisation.</p>
    </section><p className="session-footnote">Smart Industrial Intelligence Platform · Énergie solaire</p></div>
  </main>
}
