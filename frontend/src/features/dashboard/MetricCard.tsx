import type { LucideIcon } from 'lucide-react'
import { formatNumber } from '../../shared/format'

export function MetricCard({ label, value, unit, note, icon: Icon, teal = false }: {
  label: string, value: number | null, unit: string, note: string, icon: LucideIcon, teal?: boolean,
}) {
  return <article className="metric-card">
    <div className={`metric-icon ${teal ? 'teal' : ''}`}><Icon size={21} strokeWidth={1.7} /></div>
    <div className="metric-content"><p>{label}</p><strong>{formatNumber(value)} <span>{unit}</span></strong><small>{note}</small></div>
  </article>
}
