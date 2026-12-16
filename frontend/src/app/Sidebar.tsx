import { Activity, Bell, ChartNoAxesCombined, FlaskConical, LayoutDashboard, Layers, Settings2, Wrench } from 'lucide-react'
import { NavLink } from 'react-router'
import { useSession } from './SessionContext'
import { useInstallation } from './InstallationContext'

const pages = [
  { to: '/dashboard/connected', title: 'Dashboard', icon: LayoutDashboard },
  { to: '/equipment/connected', title: 'Équipements', icon: Layers },
  { to: '/diagnostics', title: 'Diagnostic IA', icon: Activity },
  { to: '/alerts', title: 'Alertes', icon: Bell },
  { to: '/maintenance', title: 'Maintenance', icon: Wrench },
  { to: '/simulation', title: 'Simulation', icon: FlaskConical },
]
export function Sidebar() {
  const { profile } = useSession(), { installation } = useInstallation()
  return <div className="sidebar-content"><NavLink className="brand" to={installation ? '/dashboard/connected' : '/administration'} aria-label="SIIP, accueil"><span className="brand-symbol"><ChartNoAxesCombined size={28} strokeWidth={2.2} /></span><span><strong>SIIP</strong><small>Industrial Intelligence</small></span></NavLink>
    <nav aria-label="Navigation principale" className="navigation">{installation && pages.map(({ to, title, icon: Icon }) => <NavLink key={to} className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`} to={to}><Icon size={19} /><span>{title}</span></NavLink>)}
      {profile?.administrator && <NavLink className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`} to="/administration"><Settings2 size={19} /><span>Administration</span></NavLink>}
    </nav><div className="sidebar-bottom"><span className="demo-avatar">{profile?.displayName.split(' ').map(s => s[0]).join('').slice(0, 2).toUpperCase() ?? 'SI'}</span><div><strong>{profile?.displayName ?? 'Mon compte'}</strong><small>{profile?.administrator ? 'Administrateur' : 'Espace photovoltaïque'}</small></div></div>
  </div>
}
