import type { ReactNode } from 'react'

export type Tone = 'blue' | 'green' | 'amber' | 'red' | 'neutral'

export function Badge({ children, tone = 'neutral' }: { children: ReactNode, tone?: Tone }) {
  return <span className={`badge badge-${tone}`}><span className="badge-dot" />{children}</span>
}
