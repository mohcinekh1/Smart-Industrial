import { useId } from 'react'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { MeasurementKey, Observation, Period } from '../../shared/types'
import { formatHour, formatNumber } from '../../shared/format'
import { minuteOfDay } from './dashboard-data'

export default function ProductionChart({ observations, metric, period }: {
  observations: Observation[], metric: MeasurementKey, period: Period,
}) {
  const id = useId().replaceAll(':', '')
  const unit = metric === 'acPowerKw' ? 'kW' : 'W/m²'
  const color = metric === 'acPowerKw' ? '#315cee' : '#078879'
  const data = observations.map(row => ({ minute: minuteOfDay(row), value: row[metric] }))
  return (
    <div className="production-chart" aria-label={`Courbe des mesures, ${unit}. Les lacunes interrompent la courbe.`}>
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <AreaChart data={data} margin={{ top: 13, right: 16, left: 0, bottom: 3 }} accessibilityLayer>
          <defs><linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity={.2} />
            <stop offset="100%" stopColor={color} stopOpacity={.015} />
          </linearGradient></defs>
          <CartesianGrid stroke="#e8edf4" vertical={false} />
          <XAxis dataKey="minute" type="number" domain={period === 'day' ? [0, 1440] : [720, 1080]}
            ticks={period === 'day' ? [0, 240, 480, 720, 960, 1200, 1440] : [720, 780, 840, 900, 960, 1020, 1080]}
            tickFormatter={formatHour} tickLine={false} axisLine={false}
            tick={{ fill: '#63758b', fontSize: 13 }} dy={8} minTickGap={20} />
          <YAxis tickLine={false} axisLine={false} width={48} tickCount={5}
            tickFormatter={value => formatNumber(Number(value), false)}
            tick={{ fill: '#63758b', fontSize: 13 }} />
          <Tooltip formatter={value => [formatNumber(typeof value === 'number' ? value : null), unit]}
            labelFormatter={value => formatHour(Number(value))}
            contentStyle={{ borderRadius: 8, borderColor: '#dde5ee', fontSize: 14 }}
            cursor={{ stroke: '#a0b3ce', strokeDasharray: '4 4' }} />
          <Area dataKey="value" type="linear" stroke={color} strokeWidth={2.3}
            fill={`url(#${id})`} connectNulls={false} isAnimationActive={false} name={unit} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}
