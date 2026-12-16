export type MonitorContext = { site: string, equipment: string, sensor: string, source: string }
export type MonitorEvent = { eventId: string, entityVersion: string | null, occurredAt: string, sourceKind: string,
  qualityStatus: string | null, correlationId: string, installationId: string, equipmentId: string, sensorId: string, sourceId: string }

export function parseMonitorEvent(raw: string, expected: MonitorContext): MonitorEvent | null {
  try {
    const v: unknown = JSON.parse(raw)
    if (!v || typeof v !== 'object' || Array.isArray(v)) return null
    const e = v as Record<string, unknown>
    if (typeof e.eventId !== 'string' || !/^[0-9a-f]{64}$/.test(e.eventId)
      || !(e.entityVersion === null || (typeof e.entityVersion === 'string' && Number.isFinite(Date.parse(e.entityVersion))))
      || typeof e.occurredAt !== 'string' || !Number.isFinite(Date.parse(e.occurredAt))
      || typeof e.sourceKind !== 'string' || !(e.qualityStatus === null || ['VALID', 'MISSING', 'INVALID'].includes(String(e.qualityStatus)))
      || typeof e.correlationId !== 'string' || e.installationId !== expected.site || e.equipmentId !== expected.equipment
      || e.sensorId !== expected.sensor || e.sourceId !== expected.source) return null
    return e as MonitorEvent
  } catch { return null }
}

/** Event payloads only invalidate; the authenticated REST snapshot remains authoritative. */
export function watchMonitor(context: MonitorContext, callbacks: {
  onOpen: () => void, onDisconnect: () => void, onChanged: () => void, onRevoked: () => void
}): () => void {
  const path = `/api/v1/installations/${encodeURIComponent(context.site)}/equipment/${encodeURIComponent(context.equipment)}`
    + `/sensors/${encodeURIComponent(context.sensor)}/monitoring/events?${new URLSearchParams({ sourceId: context.source })}`
  let lastId: string | null = null
  let closed = false
  let timer: ReturnType<typeof setTimeout> | undefined
  let watchdog: ReturnType<typeof setTimeout> | undefined
  let stream: EventSource | undefined
  function disconnected(current: EventSource) {
    if (closed || stream !== current) return
    stream = undefined; current.close(); if (watchdog) clearTimeout(watchdog); callbacks.onDisconnect()
    timer = setTimeout(connect, 5000)
  }
  function markAlive(current: EventSource) {
    if (watchdog) clearTimeout(watchdog)
    watchdog = setTimeout(() => disconnected(current), 8000)
  }
  function connect() {
    if (closed) return
    const current = new EventSource(path)
    stream = current
    current.onopen = () => { if (!closed && stream === current) { markAlive(current); callbacks.onOpen() } }
    current.onerror = () => disconnected(current)
    current.addEventListener('heartbeat', () => { if (!closed && stream === current) markAlive(current) })
    current.addEventListener('snapshot_changed', (event: MessageEvent<string>) => {
      if (closed || stream !== current) return
      markAlive(current)
      const parsed = parseMonitorEvent(event.data, context)
      if (parsed && parsed.eventId !== lastId) { lastId = parsed.eventId; callbacks.onChanged() }
    })
    current.addEventListener('access_revoked', () => {
      if (closed || stream !== current) return
      closed = true; current.close(); if (timer) clearTimeout(timer); if (watchdog) clearTimeout(watchdog); callbacks.onRevoked()
    })
  }
  connect()
  return () => { closed = true; stream?.close(); if (timer) clearTimeout(timer); if (watchdog) clearTimeout(watchdog) }
}
