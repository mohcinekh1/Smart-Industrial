import assert from 'node:assert/strict'
import test from 'node:test'
import { parseMonitorEvent, watchMonitor } from '../src/services/monitorStream.ts'

const context = { site: 'site', equipment: 'equip', sensor: 'sensor', source: 'source' }
const event = { eventId: 'a'.repeat(64), entityVersion: '2024-01-01T00:00:00Z', occurredAt: '2026-01-01T00:00:00Z',
  sourceKind: 'PUBLIC_DATASET', qualityStatus: 'VALID', correlationId: 'correlation', installationId: 'site', equipmentId: 'equip', sensorId: 'sensor', sourceId: 'source' }

test('le flux refuse les messages mal formés ou d’un autre contexte', () => {
  assert.equal(parseMonitorEvent(JSON.stringify(event), context)?.eventId, event.eventId)
  assert.equal(parseMonitorEvent('{', context), null)
  assert.equal(parseMonitorEvent(JSON.stringify({ ...event, sourceId: 'other' }), context), null)
  assert.equal(parseMonitorEvent(JSON.stringify({ ...event, eventId: 'invalid' }), context), null)
})

test('le flux ignore les doublons et se ferme à la révocation', () => {
  const original = Object.getOwnPropertyDescriptor(globalThis, 'EventSource')
  class FakeSource {
    static latest: FakeSource
    onopen: (() => void) | null = null
    onerror: (() => void) | null = null
    listeners: Record<string, (event: MessageEvent<string>) => void> = {}
    closed = false
    readonly url: string
    constructor(url: string) { this.url = url; FakeSource.latest = this }
    addEventListener(name: string, fn: (event: MessageEvent<string>) => void) { this.listeners[name] = fn }
    close() { this.closed = true }
    emit(name: string, data: string) { this.listeners[name]({ data } as MessageEvent<string>) }
  }
  Object.defineProperty(globalThis, 'EventSource', { value: FakeSource, configurable: true, writable: true })
  try {
    let opened=0, disconnected=0, changed=0, revoked=0
    const close = watchMonitor(context, { onOpen: () => opened++, onDisconnect: () => disconnected++,
      onChanged: () => changed++, onRevoked: () => revoked++ })
    const stream=FakeSource.latest
    assert.match(stream.url, /monitoring\/events\?sourceId=source$/)
    stream.onopen?.()
    stream.emit('snapshot_changed', JSON.stringify(event))
    stream.emit('snapshot_changed', JSON.stringify(event))
    stream.emit('snapshot_changed', JSON.stringify({ ...event, sourceId: 'other' }))
    stream.emit('snapshot_changed', JSON.stringify({ ...event, eventId: 'b'.repeat(64) }))
    stream.emit('access_revoked', '')
    assert.deepEqual([opened, disconnected, changed, revoked], [1, 0, 2, 1])
    assert.equal(stream.closed, true)
    close()
    const closeSecond = watchMonitor(context, { onOpen: () => opened++, onDisconnect: () => disconnected++,
      onChanged: () => changed++, onRevoked: () => revoked++ })
    const second=FakeSource.latest
    second.onerror?.()
    assert.equal(disconnected, 1)
    assert.equal(second.closed, true)
    closeSecond()
  } finally {
    if (original) Object.defineProperty(globalThis, 'EventSource', original)
    else Reflect.deleteProperty(globalThis, 'EventSource')
  }
})
