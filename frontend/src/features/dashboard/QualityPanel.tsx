import { ArrowUpRight, Check, Minus } from 'lucide-react'
import type { CSSProperties } from 'react'
import type { Observation } from '../../shared/types'
import { formatNumber } from '../../shared/format'
import { describeChannel, summarize } from './dashboard-data'

export function QualityPanel({ observations, onInspect }: { observations: Observation[], onInspect: () => void }) {
  const summary = summarize(observations, 15)
  const channels = [
    { label: 'Puissance AC', key: 'acPowerKw' },
    { label: 'Irradiance POA', key: 'irradianceWm2' },
    { label: 'Température', key: 'temperatureC' },
  ] as const
  return <section className="panel quality-panel" aria-labelledby="quality-heading">
    <div className="panel-heading"><h2 id="quality-heading">Qualité des mesures</h2></div>
    <div className="quality-overview">
      <div className="quality-ring" style={{ '--coverage': `${summary.coverage}%` } as CSSProperties}
        role="img" aria-label={`${formatNumber(summary.coverage)} % de créneaux complets`}>
        <div><strong>{formatNumber(summary.coverage)}<small>%</small></strong><span>3 mesures</span></div>
      </div>
      <div className="quality-channels">
        {channels.map(channel => {
          const count = describeChannel(observations, channel.key).count
          return <div key={channel.key}>
            <span className={count === observations.length ? 'check-icon' : 'partial-icon'}>
              {count === observations.length ? <Check size={12} /> : <Minus size={12} />}
            </span>
            <span>{channel.label}</span><strong>{count}/{observations.length}</strong>
          </div>
        })}
      </div>
    </div>
    <div className="quality-note">
      <strong>{summary.incomplete} créneaux incomplets</strong>
      <p>{summary.incomplete === 0
        ? 'Les trois mesures sont présentes sur tous les créneaux de la sélection.'
        : `Les trois mesures sont présentes sur ${summary.complete} créneaux. Les valeurs absentes restent visibles dans le bilan.`}</p>
      <button className="text-button" onClick={onInspect}>Examiner les lacunes <ArrowUpRight size={15} /></button>
    </div>
  </section>
}
