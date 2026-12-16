import { useState } from 'react'
import { ChevronDown, CircleHelp, Database, Info, Search, Sun, Thermometer, Zap } from 'lucide-react'
import { Badge } from '../../components/ui/Badge'
import { EquipmentVisuals } from './EquipmentVisuals'
import { Link } from 'react-router'
import './equipment.css'

// Référentiel illustratif : seules les grandeurs présentes dans la fixture PVDAQ sont associées.
const equipment = [
  { id: 'meter', name: 'Compteur AC du site', type: 'Compteur électrique', icon: Zap,
    description: 'Mesure de la puissance active au niveau du site.',
    channels: [{ name: 'Puissance AC', unit: 'kW', description: 'Puissance active moyenne au compteur.' }] },
  { id: 'weather', name: 'Station météo', type: 'Station météorologique', icon: Sun,
    description: 'Mesures environnementales associées au site.',
    channels: [{ name: 'Irradiance POA', unit: 'W/m²', description: 'Irradiance dans le plan des panneaux.' },
      { name: 'Température ambiante', unit: '°C', description: 'Température de l’air.' }] },
] as const

export function Equipment() {
  const [query, setQuery] = useState('')
  const normalized = query.trim().toLocaleLowerCase('fr')
  const visible = equipment.filter(item => [item.name, item.type, ...item.channels.map(channel => channel.name)]
    .some(value => value.toLocaleLowerCase('fr').includes(normalized)))

  return <main id="main-content" className="dashboard equipment-page" tabIndex={-1}>
    <div className="page-heading"><div><h1>Équipements solaires</h1>
      <p>Référentiel de démonstration du site PVDAQ 2107.</p></div></div>
    <div className="demo-banner" role="note"><Info size={17} />
      <p><strong>Données DEMO</strong><span> — référentiel illustratif, non connecté.</span></p>
      <Badge tone="blue">PVDAQ 2107</Badge>
    </div>
    <p><Link className="session-entry" to="/equipment/connected">Consulter les équipements de mon installation</Link></p>

    <EquipmentVisuals />

    <section className="equipment-intro" aria-labelledby="equipment-context">
      <div><span className="equipment-context-icon"><Database size={20} /></span><div>
        <h2 id="equipment-context">Périmètre observé</h2>
        <p>Deux équipements illustrent les trois mesures utilisées dans le Dashboard : puissance AC, irradiance et température.</p>
      </div></div>
      <Badge tone="neutral">Historique uniquement</Badge>
    </section>

    <section className="panel equipment-list" aria-labelledby="equipment-list-heading">
      <div className="equipment-list-heading"><div><h2 id="equipment-list-heading">Référentiel des équipements</h2>
        <p>Consultez les mesures associées à chaque équipement de démonstration.</p></div>
        <label className="equipment-search"><Search size={17} aria-hidden="true" />
          <span className="sr-only">Rechercher un équipement</span>
          <input type="search" value={query} onChange={event => setQuery(event.target.value)}
            placeholder="Rechercher un équipement" />
        </label>
      </div>
      <div className="equipment-list-labels" aria-hidden="true"><span>Équipement</span><span>Mesures disponibles</span><span>Provenance</span><span /></div>
      {visible.length ? <div className="equipment-rows">{visible.map(item => <details className="equipment-row" key={item.id}>
        <summary>
          <span className="equipment-identity"><span className="equipment-icon"><item.icon size={20} /></span>
            <span><strong>{item.name}</strong><small>{item.type}</small></span></span>
          <span className="equipment-measures">{item.channels.map(channel => <span key={channel.name}>{channel.name} <small>· {channel.unit}</small></span>)}</span>
          <span className="equipment-provenance"><Badge tone="blue">PVDAQ 2107 · DEMO</Badge></span>
          <ChevronDown className="equipment-chevron" size={18} aria-hidden="true" />
        </summary>
        <div className="equipment-expanded"><p>{item.description}</p><h3>Mesures associées</h3>
          <ul>{item.channels.map(channel => <li key={channel.name}>
            {channel.name === 'Température ambiante' ? <Thermometer size={16} /> : <item.icon size={16} />}
            <span><strong>{channel.name} <small>· {channel.unit}</small></strong><small>{channel.description}</small></span>
          </li>)}</ul>
          <p className="equipment-disclaimer">Ce regroupement illustre le périmètre des données préparées ; aucune configuration matérielle ni état actuel n’est vérifié ici.</p>
        </div>
      </details>)}</div> : <div className="equipment-empty" role="status"><Search size={22} />
        <strong>Aucun équipement trouvé</strong><p>Essayez un autre nom ou une autre mesure.</p>
        <button className="text-button" onClick={() => setQuery('')}>Effacer la recherche</button>
      </div>}
      <div className="equipment-list-footer">{visible.length} équipement{visible.length > 1 ? 's' : ''} affiché{visible.length > 1 ? 's' : ''} · Données de démonstration</div>
    </section>

    <div className="equipment-notice"><CircleHelp size={19} /><div><strong>À propos de cette vue</strong>
      <p>Cette page présente un exemple de référentiel local. L’état en temps réel, la configuration et la commande des équipements ne sont pas disponibles.</p></div></div>
    <footer className="dashboard-footer"><span><Database size={13} />PVDAQ 2107 · données historiques · CC BY 4.0</span>
      <span><CircleHelp size={13} />Consultation locale</span></footer>
  </main>
}
