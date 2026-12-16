import { ExternalLink } from 'lucide-react'
import { Dialog } from '../../components/ui/Dialog'
import type { DemoScenario, ScreenState } from '../../shared/types'

export function DemoControls({ open, onClose, screen, onScreen, scenario, onScenario }: {
  open: boolean, onClose: () => void, screen: ScreenState, onScreen: (value: ScreenState) => void,
  scenario: DemoScenario, onScenario: (value: DemoScenario) => void,
}) {
  return <Dialog open={open} onClose={onClose} title="Mode démonstration">
    <p className="dialog-description">Cet aperçu utilise trois journées de mesures historiques de PVDAQ 2107,
      copiées avec leurs lacunes. La période du 20 au 22 octobre 2024 est consultable localement.</p>
    <div className="provenance-details">
      <div><span>Origine des observations</span><strong>Dataset public · PVDAQ 2107</strong></div>
      <div><span>Usage dans cet écran</span><strong>Fixture de démonstration</strong></div>
      <div><span>Pas de mesure</span><strong>15 minutes</strong></div>
      <div><span>Fuseau du site</span><strong>America/Los_Angeles · UTC−7</strong></div>
    </div>
    <h3>Tester les états de l’interface</h3>
    <p className="muted-text">Ces scénarios changent l’affichage. Les mesures historiques conservent leurs valeurs.</p>
    <p className="method-note"><strong>Calcul de l’énergie estimée :</strong> somme des puissances AC moyennes disponibles,
      multipliées par 15 minutes. Les créneaux manquants ne sont pas estimés ; la couverture est affichée sur la carte.</p>
    <div className="demo-fields">
      <label className="field-label">Affichage des données
        <select value={screen} onChange={event => onScreen(event.target.value as ScreenState)}>
          <option value="ready">Données disponibles</option><option value="loading">Chargement</option>
          <option value="empty">Aucune donnée</option><option value="error">Erreur de chargement</option>
          <option value="unavailable">Source indisponible</option>
        </select>
      </label>
      <label className="field-label">État du site illustré
        <select value={scenario} onChange={event => onScenario(event.target.value as DemoScenario)}>
          <option value="normal">Normal</option><option value="warning">Avertissement</option>
          <option value="critical">Critique</option><option value="offline">Hors ligne</option>
        </select>
      </label>
    </div>
    <div className="dialog-actions"><a href="https://data.openei.org/submissions/4568" target="_blank"
      rel="noreferrer" className="text-button">Source OEDI et licence CC BY 4.0 <ExternalLink size={14} /></a>
      <button className="button button-primary" onClick={onClose}>Voir le Dashboard</button>
    </div>
  </Dialog>
}
