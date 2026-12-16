import { CartesianGrid, Legend, Line, LineChart, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

export type ChartPoint = { at: string, observed: number | null, reference?: number | null, baseline?: number | null, flag?: boolean }
export default function ModelChart({ points, referenceName, unit = 'kW', zone = 'America/Los_Angeles', step = 900000, selected }: {
  points: ChartPoint[], referenceName?: string, unit?: string, zone?: string, step?: number, selected?: string,
}) {
  const format = new Intl.DateTimeFormat('fr-FR', { hour: '2-digit', minute: '2-digit', timeZone: zone })
  const data: { x: number, observed: number | null, reference?: number | null, baseline?: number | null }[] = []
  for (const point of points) {
    const x = Date.parse(point.at), previous = data.at(-1)
    if (previous && x - previous.x > step) data.push({ x: previous.x + step, observed: null, reference: null, baseline: null })
    data.push({ ...point, x })
  }
  return <div className="model-chart" role="img" aria-label={`Courbe des mesures et ${referenceName ?? 'de production'}, en ${unit}. Les lacunes interrompent les lignes.`}>
    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
      <LineChart data={data} margin={{ top: 18, right: 20, bottom: 8, left: 0 }} accessibilityLayer>
        <CartesianGrid stroke="#e9eef5" vertical={false} />
        <XAxis dataKey="x" type="number" domain={['dataMin', 'dataMax']} tickFormatter={v => format.format(v)} tickLine={false} axisLine={false} minTickGap={32} tick={{ fill: '#6a7c94', fontSize: 12 }} />
        <YAxis width={52} tickLine={false} axisLine={false} tick={{ fill: '#6a7c94', fontSize: 12 }} />
        <Tooltip labelFormatter={v => format.format(Number(v))} formatter={(v, name) => [typeof v === 'number' ? `${v.toLocaleString('fr-FR', { maximumFractionDigits: 1 })} ${unit}` : '—', name]}
          contentStyle={{ border: '1px solid #dfe7f2', borderRadius: 10, fontSize: 13 }} />
        <Legend iconType="plainline" wrapperStyle={{ fontSize: 12, paddingTop: 14 }} />
        <Line dataKey="observed" name="Production mesurée" stroke="#315cee" strokeWidth={2.5} dot={false} connectNulls={false} isAnimationActive={false} />
        {referenceName && <Line dataKey="reference" name={referenceName} stroke="#07978a" strokeWidth={2} strokeDasharray="5 4" dot={false} connectNulls={false} isAnimationActive={false} />}
        {points.some(p => p.baseline !== undefined) && <Line dataKey="baseline" name="Persistance" stroke="#a4afc0" strokeWidth={1.5} dot={false} isAnimationActive={false} />}
        {selected && <ReferenceLine x={Date.parse(selected)} stroke="#df9d39" strokeDasharray="3 3" />}
        {points.filter(p => p.flag && p.observed !== null).map(p => <ReferenceDot key={p.at} x={Date.parse(p.at)} y={p.observed!} r={4} fill="#dd9b35" stroke="#fff" strokeWidth={1.5} />)}
      </LineChart>
    </ResponsiveContainer>
  </div>
}
