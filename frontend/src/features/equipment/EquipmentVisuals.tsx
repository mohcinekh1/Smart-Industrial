import { useState } from 'react'
import { ArrowUpRight, Box, Gauge, Radio, Sun, Zap } from 'lucide-react'

const equipmentTypes = [
  {
    id: 'panneau', name: 'Panneau solaire', category: 'Production photovoltaïque', icon: Sun,
    image: '/equipment-visuals/panneau.png',
    role: 'Capte la lumière du soleil et la transforme en électricité continue.',
    measures: 'Selon l’installation : tension, courant et température du module.',
    context: 'Les mesures peuvent concerner un panneau, une chaîne ou un groupe de panneaux.',
  },
  {
    id: 'onduleur', name: 'Onduleur', category: 'Conversion électrique', icon: Zap,
    image: '/equipment-visuals/onduleur.png',
    role: 'Transforme l’électricité continue des panneaux en électricité alternative.',
    measures: 'Selon l’équipement : puissance AC, tension, courant et température.',
    context: 'Les mesures disponibles dépendent des capteurs et du raccordement de l’onduleur.',
  },
  {
    id: 'compteur', name: 'Compteur AC', category: 'Mesure électrique', icon: Gauge,
    image: '/equipment-visuals/compteur.png',
    role: 'Mesure la production électrique au point où le compteur est installé.',
    measures: 'Selon le compteur : puissance en kW et énergie en kWh.',
    context: 'Les données PVDAQ disponibles mesurent la puissance AC au niveau du site.',
  },
  {
    id: 'meteo', name: 'Station météo', category: 'Conditions du site', icon: Sun,
    image: '/equipment-visuals/meteo.png',
    role: 'Regroupe des mesures décrivant les conditions autour de la centrale.',
    measures: 'Selon la station : irradiance en W/m², température en °C et vent.',
    context: 'Les mesures PVDAQ disponibles comprennent l’irradiance POA et la température ambiante.',
  },
  {
    id: 'capteur', name: 'Capteur', category: 'Observation', icon: Radio,
    image: '/equipment-visuals/capteur.png',
    role: 'Mesure une grandeur physique ou électrique pour la rendre consultable.',
    measures: 'Exemples : température, irradiance, tension ou courant.',
    context: 'Chaque capteur doit être associé à son périmètre réel : panneau, équipement ou centrale.',
  },
] as const

export function EquipmentVisuals() {
  const [selectedId, setSelectedId] = useState<(typeof equipmentTypes)[number]['id']>('panneau')
  const selected = equipmentTypes.find(item => item.id === selectedId) ?? equipmentTypes[0]

  return <section className="equipment-explorer" aria-labelledby="equipment-explorer-heading">
    <div className="explorer-heading"><div><span className="explorer-eyebrow">DÉCOUVRIR LE SOLAIRE</span>
      <h2 id="equipment-explorer-heading">Visualiser les équipements</h2>
      <p>Sélectionnez un équipement pour comprendre son rôle et ses mesures possibles.</p>
    </div><span className="explorer-demo"><Box size={14} /> Illustrations des équipements</span></div>
    <div className="explorer-layout">
      <div className="explorer-options" role="group" aria-label="Types d’équipements">
        {equipmentTypes.map(item => <button key={item.id} className="explorer-option"
          aria-pressed={selectedId === item.id} onClick={() => setSelectedId(item.id)}>
          <span className="explorer-option-icon"><item.icon size={18} /></span>
          <span><strong>{item.name}</strong><small>{item.category}</small></span><ArrowUpRight className="explorer-option-arrow" size={15} />
        </button>)}
      </div>
      <article className="explorer-detail" aria-live="polite">
        <div className="explorer-visual"><div className="explorer-visual-meta"><span>VUE ILLUSTRATIVE</span><span>Vue générique</span></div>
          <img src={selected.image} alt={`Illustration : ${selected.name}`} />
          <span className="explorer-visual-foot">Visuel générique · pas une représentation du site PVDAQ</span>
        </div>
        <div className="explorer-info"><p className="explorer-category">{selected.category}</p>
          <h3>{selected.name}</h3><p className="explorer-role">{selected.role}</p>
          <dl><div><dt>Mesures possibles</dt><dd>{selected.measures}</dd></div>
            <div><dt>À savoir</dt><dd>{selected.context}</dd></div></dl>
        </div>
      </article>
    </div>
    <p className="explorer-disclaimer">Ces exemples expliquent les types d’équipements : ils ne confirment ni leur présence, ni leur état, ni leurs mesures sur une centrale réelle.</p>
  </section>
}
