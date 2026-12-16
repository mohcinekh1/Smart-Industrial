import { FlaskConical } from 'lucide-react'

export const demonstrationWorkspace = import.meta.env.VITE_SIIP_WORKSPACE === 'demonstration'

export function WorkspaceNotice() {
  if (!demonstrationWorkspace) return null
  return <div className="workspace-notice" role="note">
    <FlaskConical size={21} aria-hidden="true" />
    <p><strong>Environnement de démonstration</strong><span>Observations historiques PVDAQ · comptes et interventions de démonstration.</span></p>
  </div>
}
