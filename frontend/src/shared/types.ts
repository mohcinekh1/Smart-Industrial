export interface Observation {
  timestampUtc: string
  timestampLocal: string
  acPowerKw: number | null
  irradianceWm2: number | null
  temperatureC: number | null
}

export type MeasurementKey = 'acPowerKw' | 'irradianceWm2' | 'temperatureC'
export type Period = 'day' | 'afternoon'
export type ScreenState = 'ready' | 'loading' | 'empty' | 'error' | 'unavailable'
export type DemoScenario = 'normal' | 'warning' | 'critical' | 'offline'
