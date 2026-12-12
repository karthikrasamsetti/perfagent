import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createToastStore } from './Toasts'

describe('workspace toasts', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('expires successes and information on their own schedule and keeps errors', () => {
    const store = createToastStore()
    store.notify({ kind: 'success', text: 'Saved' })
    store.notify({ kind: 'info', text: 'Choose a project' })
    const error = store.notify({ kind: 'error', text: 'Sign in again' })

    vi.advanceTimersByTime(4999)
    expect(store.snapshot()).toHaveLength(3)
    vi.advanceTimersByTime(1)
    expect(store.snapshot().map(toast => toast.kind)).toEqual(['info', 'error'])
    vi.advanceTimersByTime(1000)
    expect(store.snapshot().map(toast => toast.kind)).toEqual(['error'])
    vi.advanceTimersByTime(60000)
    expect(store.snapshot()).toHaveLength(1)
    store.dismiss(error)
    expect(store.snapshot()).toEqual([])
  })

  it('keeps the remaining time paused until both pointer and focus leave', () => {
    const store = createToastStore()
    const id = store.notify({ kind: 'success', text: 'Saved' })
    vi.advanceTimersByTime(3000)
    store.pause(id, 'pointer', true)
    store.pause(id, 'focus', true)
    store.pause(id, 'pointer', false)
    vi.advanceTimersByTime(10000)
    expect(store.snapshot()).toHaveLength(1)
    store.pause(id, 'focus', false)
    vi.advanceTimersByTime(1999)
    expect(store.snapshot()).toHaveLength(1)
    vi.advanceTimersByTime(1)
    expect(store.snapshot()).toHaveLength(0)
  })

  it('evicts the oldest entry and cancels its timer', () => {
    const store = createToastStore()
    const listener = vi.fn()
    const unsubscribe = store.subscribe(listener)
    store.notify({ kind: 'success', text: 'Oldest' })
    for (const text of ['One', 'Two', 'Three']) store.notify({ kind: 'error', text })
    expect(store.snapshot().map(toast => toast.text)).toEqual(['One', 'Two', 'Three'])
    vi.advanceTimersByTime(5000)
    expect(listener).toHaveBeenCalledTimes(4)
    unsubscribe()
    store.dismiss(store.snapshot()[0].id)
    expect(listener).toHaveBeenCalledTimes(4)
  })
})
