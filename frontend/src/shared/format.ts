const decimal = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 1 })
const whole = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 })
const date = new Intl.DateTimeFormat('fr-FR', {
  day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC',
})

export function formatNumber(value: number | null, fraction = true) {
  return value === null ? '—' : (fraction ? decimal : whole).format(value)
}

export function formatDate(value: string) {
  return date.format(new Date(value + 'T12:00:00Z'))
}

export function formatHour(value: number) {
  return String(Math.floor(value / 60)).padStart(2, '0') + ':' + String(value % 60).padStart(2, '0')
}
