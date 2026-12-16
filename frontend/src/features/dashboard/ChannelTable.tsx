import { Sun, Thermometer, Zap } from 'lucide-react'
import { Badge } from '../../components/ui/Badge'
import type { Observation } from '../../shared/types'
import { formatNumber } from '../../shared/format'
import { describeChannel } from './dashboard-data'

const channels = [
  { key: 'acPowerKw', label: 'Compteur AC', sensor: 'Puissance active du site', unit: 'kW', icon: Zap },
  { key: 'irradianceWm2', label: 'Irradiance POA', sensor: 'Plan des panneaux', unit: 'W/m²', icon: Sun },
  { key: 'temperatureC', label: 'Température ambiante', sensor: 'Station météo', unit: '°C', icon: Thermometer },
] as const

export function ChannelTable({ observations }: { observations: Observation[] }) {
  return <section className="panel channel-panel" aria-labelledby="channels-heading">
    <div className="panel-heading"><h2 id="channels-heading">Périmètre observé</h2></div>
    <p className="table-hint">Faites défiler le tableau horizontalement pour voir toutes les colonnes.</p>
    <div className="table-scroll" role="region" aria-label="Mesures du site" tabIndex={0}>
      <table className="channel-table">
        <thead><tr><th>Mesure</th><th>Dernier relevé</th><th>Valeur</th><th>Disponibilité</th></tr></thead>
        <tbody>{channels.map(channel => {
          const data = describeChannel(observations, channel.key)
          return <tr key={channel.key}>
            <td><div className="channel-name"><channel.icon size={18} /><span><strong>{channel.label}</strong><small>{channel.sensor}</small></span></div></td>
            <td>{data.time}</td><td className="numeric">{formatNumber(data.value)} <span>{channel.unit}</span></td>
            <td><Badge tone={data.count === observations.length ? 'green' : 'amber'}>
              {data.count}/{observations.length} reçus
            </Badge></td>
          </tr>
        })}</tbody>
      </table>
    </div>
  </section>
}
