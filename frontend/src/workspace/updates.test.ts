import { afterEach, expect, it, vi } from 'vitest'
import { followWorkspaceUpdates } from './updates'

afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })

function stubPage() {
  const events = { addEventListener() {}, removeEventListener() {} }
  vi.stubGlobal('document', { ...events, visibilityState: 'visible', documentElement: { dataset: { demo: 'true' } } })
  vi.stubGlobal('window', { ...events, setTimeout, clearTimeout })
}

it('polls slower while idle and at the normal pace while something moves', async () => {
  vi.useFakeTimers()
  stubPage()
  let idle = true
  const refresh = vi.fn()
  const follow = followWorkspaceUpdates({ refresh, enabled: () => true, interval: 10_000, idleInterval: 30_000, idle: () => idle })
  await vi.advanceTimersByTimeAsync(10_000)
  expect(refresh).toHaveBeenCalledTimes(1)
  await vi.advanceTimersByTimeAsync(20_000)
  expect(refresh).toHaveBeenCalledTimes(1)
  await vi.advanceTimersByTimeAsync(10_000)
  expect(refresh).toHaveBeenCalledTimes(2)
  idle = false
  await vi.advanceTimersByTimeAsync(30_000)
  expect(refresh).toHaveBeenCalledTimes(3)
  await vi.advanceTimersByTimeAsync(10_000)
  expect(refresh).toHaveBeenCalledTimes(4)
  follow.dispose()
  await vi.advanceTimersByTimeAsync(60_000)
  expect(refresh).toHaveBeenCalledTimes(4)
})
