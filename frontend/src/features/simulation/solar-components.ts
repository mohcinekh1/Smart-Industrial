import { Activity, Gauge, Layers, Sun } from 'lucide-react'

export const solarComponents = [
  { id: 'panels', name: 'Panneaux solaires', kind: 'Production photovoltaïque', icon: Layers,
    description: 'Les panneaux captent la lumière et produisent de l’électricité continue.',
    measures: 'Selon les capteurs installés : tension, courant ou température.',
  },
  { id: 'inverter', name: 'Onduleur', kind: 'Conversion électrique', icon: Activity,
    description: 'L’onduleur transforme le courant continu en courant alternatif.',
    measures: 'Selon l’instrumentation : puissance, tension ou courant AC.',
  },
  { id: 'meter', name: 'Compteur AC', kind: 'Mesure de production', icon: Gauge,
    description: 'Le compteur mesure la production au point où il est installé.',
    measures: 'Selon le compteur : puissance en kW et énergie en kWh.',
  },
  { id: 'weather', name: 'Station météo', kind: 'Conditions du site', icon: Sun,
    description: 'La station regroupe des mesures sur les conditions autour de la centrale.',
    measures: 'Selon la station : irradiance, température ou vitesse du vent.',
  },
] as const

export type SolarComponentId = (typeof solarComponents)[number]['id']
