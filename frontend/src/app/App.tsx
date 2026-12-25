import { useEffect, useState } from 'react'
import { Building2, ChevronRight, Home, LogOut } from 'lucide-react'
import { Link, Navigate, Route, Routes, useLocation } from 'react-router'

import { ConnectedDashboard } from '../features/dashboard/ConnectedDashboard'
import { SupervisionReportPage } from '../features/reports/SupervisionReportPage'
import { ConnectedEquipment } from '../features/equipment/ConnectedEquipment'
import { Diagnostics } from '../features/diagnostics/Diagnostics'
import { Maintenance } from '../features/maintenance/Maintenance'
import { Simulation } from '../features/simulation/Simulation'
import { Alerts } from '../features/alerts/Alerts'
import { Administration } from '../features/administration/Administration'
import { Sidebar } from './Sidebar'
import { SessionPage } from '../features/session/SessionPage'
import { WorkspaceNotice } from './WorkspaceNotice'
import { useSession } from './SessionContext'
import { useInstallation } from './InstallationContext'
import { logout, SessionError } from '../services/session'

import './shell.css'

function NotFound() { return <main id="main-content" className="route-unavailable"><h1>Page introuvable</h1><p>Cette adresse ne correspond à aucune page de votre espace.</p><Link className="button button-primary" to="/dashboard/connected">Revenir au Dashboard</Link></main> }

export function App() {
  const location = useLocation(), session = useSession(), { installation, checking } = useInstallation()
  const [busy, setBusy] = useState(false), [error, setError] = useState('')
  const reportView = location.pathname === '/dashboard/connected/report'
  const pageName = location.pathname.startsWith('/equipment') ? 'Équipements' : location.pathname === '/diagnostics' ? 'Diagnostic IA' : location.pathname === '/maintenance' ? 'Maintenance' : location.pathname === '/simulation' ? 'Simulation' : location.pathname === '/alerts' ? 'Alertes' : location.pathname === '/administration' ? 'Administration' : location.pathname === '/reports' || reportView ? 'Rapports' : 'Dashboard'
  useEffect(() => { document.title = `${location.pathname === '/connexion' || location.pathname === '/' ? 'Connexion' : pageName} · SIIP` }, [pageName, location.pathname])
  async function signOut() {
    if (busy) return
    setBusy(true); setError('')
    try { await logout(); session.clear() }
    catch (cause) { if (cause instanceof SessionError && cause.kind === 'unauthenticated') session.clear(); else setError('La déconnexion a échoué. Réessayez.') }
    finally { setBusy(false) }
  }
  if (location.pathname === '/connexion' || location.pathname === '/') return <SessionPage />
  if (session.status === 'checking' || checking) return <main className="session-page"><p role="status">Ouverture de votre espace…</p></main>
  if (session.status === 'unavailable') return <SessionPage />
  if (session.status !== 'signed_in') return <Navigate to="/connexion" replace />
  if (!installation && !session.profile?.administrator) return <Navigate to="/connexion" replace />
  if (!installation && session.profile?.administrator && location.pathname !== '/administration') return <Navigate to="/administration" replace />
  return <div className="app-shell"><a href="#main-content" className="skip-link">Aller au contenu</a>
    <aside className="desktop-sidebar"><Sidebar /></aside><div className="app-main"><header className="topbar"><nav aria-label="Fil d’Ariane" className="breadcrumb"><Home size={16} /><span>Plateforme</span><ChevronRight size={14} /><strong>{pageName}</strong></nav>
      <div className="account-topbar"><Link to="/connexion" className="workspace-selector"><Building2 size={17} />{installation?.name ?? 'Administration de plateforme'}</Link><span className="account-current-name">{session.profile?.displayName}</span><button className="text-button" type="button" disabled={busy} onClick={() => void signOut()}><LogOut size={17} />Se déconnecter</button></div></header>
      <WorkspaceNotice />{error && <p role="alert" className="session-error">{error}</p>}
      <Routes><Route path="/dashboard" element={<Navigate to="/dashboard/connected" replace />} /><Route path="/dashboard/connected" element={<ConnectedDashboard />} /><Route path="/dashboard/connected/report" element={<SupervisionReportPage />} />
        <Route path="/equipment" element={<Navigate to="/equipment/connected" replace />} /><Route path="/equipment/connected" element={<ConnectedEquipment />} /><Route path="/diagnostics" element={<Diagnostics />} /><Route path="/maintenance" element={<Maintenance />} /><Route path="/simulation" element={<Simulation />} /><Route path="/alerts" element={<Alerts />} />
        <Route path="/administration" element={session.profile?.administrator ? <Administration /> : <main id="main-content" className="dashboard"><h1>Accès réservé à l’administrateur</h1><p>Votre compte peut utiliser les pages de l’installation qui lui est attribuée.</p><Link className="button button-primary" to="/dashboard/connected">Ouvrir le Dashboard</Link></main>} /><Route path="*" element={<NotFound />} /></Routes>
    </div></div>
}
