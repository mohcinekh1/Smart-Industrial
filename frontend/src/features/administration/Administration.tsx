import { useEffect, useState, type FormEvent } from 'react'
import { ShieldCheck, UserPlus, UsersRound } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'
import { Badge } from '../../components/ui/Badge'
import { accountError, readAccounts, readAdminContext, readAdminInstallations, type Account, type AccountPage, type AdminContext, type AdminInstallation } from '../../services/accounts'
import { dateTime, Pagination } from '../workflow/WorkflowUI'
import { AccountDialog, NewAccountDialog } from './AccountDialogs'
import './accounts.css'

function Workspace({ context }: { context: AdminContext }) {
  const [params, setParams] = useSearchParams(), selected = params.get('account'), creating = params.get('new') === '1'
  const [q, setQ] = useState(''), [draftStatus, setDraftStatus] = useState(''), [filters, setFilters] = useState({ q: '', status: '' }), [index, setIndex] = useState(0), [refresh, setRefresh] = useState(0)
  const [page, setPage] = useState<AccountPage<Account> | null>(null), [sites, setSites] = useState<AdminInstallation[]>([]), [sitePage, setSitePage] = useState(0), [moreSites, setMoreSites] = useState(false), [loadingSites, setLoadingSites] = useState(false), [busy, setBusy] = useState(true), [error, setError] = useState('')
  useEffect(() => { const controller = new AbortController(); setPage(null); setError(''); setBusy(true); setSites([])
    Promise.all([readAccounts(filters.q, filters.status, index, controller.signal), readAdminInstallations(0, controller.signal)])
      .then(([accounts, installations]) => { if (!controller.signal.aborted) { setPage(accounts); setSites(installations.items); setSitePage(0); setMoreSites(installations.total > installations.items.length) } })
      .catch(cause => { if (!controller.signal.aborted) setError(accountError(cause)) }).finally(() => { if (!controller.signal.aborted) setBusy(false) })
    return () => controller.abort()
  }, [filters, index, refresh])
  async function loadSites() { if (loadingSites) return; setLoadingSites(true)
    try { const value = await readAdminInstallations(sitePage + 1); setSites(current => { const next = [...current, ...value.items]; setMoreSites(next.length < value.total); return next }); setSitePage(v => v + 1) }
    catch (cause) { setError(accountError(cause)) } finally { setLoadingSites(false) }
  }
  function search(e: FormEvent) { e.preventDefault(); setFilters({ q: q.trim(), status: draftStatus }); setIndex(0) }
  const reload = () => setRefresh(v => v + 1)
  return <><div className="accounts-banner"><ShieldCheck size={23} /><p><strong>{context.displayName} · administrateur de plateforme.</strong> Gérez les identités et les habilitations explicites. L’administration ne donne pas automatiquement accès aux mesures ; chaque accès à un site possède son propre rôle.</p></div>
    <div className="accounts-role-guide"><div><h2>Administrateur</h2><p>Gère les comptes et les attributions. Son propre accès métier doit être attribué par un autre administrateur.</p></div><div><h2>Responsable de maintenance</h2><p>Suit son installation, organise les interventions et valide les décisions de maintenance.</p></div><div><h2>Opérateur / technicien</h2><p>Consulte son site et renseigne les interventions qui lui sont affectées.</p></div></div>
    <section className="panel workflow-panel"><div className="workflow-toolbar"><div><h2><UsersRound size={22} /> Répertoire des comptes</h2><p>Comptes, statut et habilitations ; toutes les modifications sont tracées.</p></div><button className="button button-primary" onClick={() => setParams({ new: '1' })}><UserPlus size={17} /> Créer un compte</button></div>
      <form onSubmit={search} className="accounts-search"><label>Rechercher un nom ou un e-mail<input maxLength={120} value={q} onChange={e => setQ(e.target.value)} placeholder="Rechercher dans le répertoire…" /></label><label>Statut du compte<select value={draftStatus} onChange={e => setDraftStatus(e.target.value)}><option value="">Tous les statuts</option><option value="ACTIVE">Actif</option><option value="DISABLED">Désactivé</option></select></label><button className="workflow-secondary" disabled={busy}>Rechercher</button><button type="button" className="workflow-secondary" disabled={busy} onClick={reload}>Actualiser</button></form>
      {busy && <p className="workflow-empty" role="status">Lecture du répertoire autorisé…</p>}{error && <div role="alert" className="workflow-error">{error} <Link to="/connexion">Vérifier la connexion</Link></div>}
      {page && page.items.length === 0 && <div className="workflow-empty"><h3>Aucun compte pour ces critères</h3><p>Modifiez le nom, l’e-mail ou le statut recherché.</p></div>}
      {page && page.items.length > 0 && <><div className="workflow-table-wrap"><table className="workflow-table"><thead><tr><th>Identité</th><th>Statut</th><th>Rôles et accès</th><th>Création · UTC</th><th>Action</th></tr></thead><tbody>{page.items.map(a => <tr key={a.id}><td><div className="account-identity"><span className="account-avatar">{a.displayName.trim().slice(0, 2).toUpperCase()}</span><span><strong>{a.displayName}{a.id === context.userId ? ' · vous' : ''}</strong><small>{a.email}</small></span></div></td><td><Badge tone={a.status === 'ACTIVE' ? 'green' : 'neutral'}>{a.status === 'ACTIVE' ? 'Actif' : 'Désactivé'}</Badge></td><td>{a.platformAdmin && <Badge tone="blue">Administrateur</Badge>}<small>{a.localAccessCount} attribution{a.localAccessCount > 1 ? 's' : ''} locale{a.localAccessCount > 1 ? 's' : ''}</small></td><td>{dateTime(a.createdAt)}</td><td><button className="text-button" aria-label={`Gérer ${a.displayName}`} onClick={() => setParams({ account: a.id })}>Gérer →</button></td></tr>)}</tbody></table></div><Pagination page={page.page} size={page.size} total={page.total} busy={busy} change={setIndex} /></>}
    </section><p className="workflow-footnote">L’e-mail identifie le compte et reste fixe dans cette version. Les comptes désactivés et leurs anciennes attributions restent dans l’historique.</p>
    {selected && <AccountDialog key={selected} id={selected} sites={sites} moreSites={moreSites} loadingSites={loadingSites} loadSites={loadSites} close={() => setParams({})} changed={reload} />}
    {creating && !selected && <NewAccountDialog sites={sites} moreSites={moreSites} loadingSites={loadingSites} loadSites={loadSites} close={() => setParams({})} saved={id => { setParams({ account: id }); reload() }} />}</>
}
export function Administration() {
  const [context, setContext] = useState<AdminContext | null>(null), [error, setError] = useState(''), [attempt, setAttempt] = useState(0)
  useEffect(() => { const controller = new AbortController(); setContext(null); setError(''); readAdminContext(controller.signal).then(value => { if (!controller.signal.aborted) setContext(value) }).catch(cause => { if (!controller.signal.aborted) setError(accountError(cause)) }); return () => controller.abort() }, [attempt])
  return <main id="main-content" className="dashboard workflow-page" tabIndex={-1}><div className="workflow-heading"><div><span className="workflow-eyebrow">ADMINISTRATION · IDENTITÉS ET ACCÈS</span><h1>Comptes et rôles</h1><p>Organiser les utilisateurs de la plateforme photovoltaïque et leurs accès aux installations.</p></div><Badge tone="blue">Administration commune</Badge></div>
    {error && <section className="panel workflow-empty"><h2>Administration indisponible</h2><p role="alert">{error}</p><Link className="button button-primary" to="/connexion">Se connecter</Link><button className="text-button" onClick={() => setAttempt(v => v + 1)}>Réessayer</button></section>}
    {!context && !error && <p role="status">Vérification des droits d’administration…</p>}
    {context?.administrator && <Workspace key={context.userId} context={context} />}
    {context && !context.administrator && <section className="panel workflow-empty"><ShieldCheck size={34} /><h2>{context.bootstrapAvailable ? 'Le premier administrateur reste à initialiser' : 'Accès réservé aux administrateurs'}</h2><p>{context.bootstrapAvailable ? 'Le propriétaire du projet choisit ses identifiants dans un terminal privé. Aucun compte administrateur par défaut n’est installé et cette page ne propose pas d’inscription publique.' : 'Votre compte peut consulter ses installations autorisées. La liste des autres utilisateurs et les modifications de rôles restent réservées à un administrateur.'}</p>{context.bootstrapAvailable && <><code className="account-bootstrap-command">./scripts/initialize-admin-local.ps1</code><p>Exécuter cette commande depuis le dossier du projet, puis se connecter avec les identifiants choisis. Les comptes existants sont conservés.</p></>}<Link className="button button-primary" to="/connexion">Ouvrir la connexion</Link></section>}
  </main>
}
