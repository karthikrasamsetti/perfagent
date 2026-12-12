import { useEffect, useState, useSyncExternalStore } from 'react'
import { createPortal } from 'react-dom'
import { Icon } from './Icon'

type ToastAction = { label: string } & ({ href: string } | { onClick: () => void })
type Notice = { kind: 'success' | 'info' | 'error'; text: string; action?: ToastAction }
type Toast = Notice & { id: number; shown: number }
type PauseReason = 'pointer' | 'focus'

const duration = { success: 5000, info: 6000, error: 0 }

export function createToastStore() {
  let toasts: Toast[] = []
  let nextId = 0
  const listeners = new Set<() => void>()
  const timers = new Map<number, {
    remaining: number; started: number; handle?: ReturnType<typeof setTimeout>; paused: Set<PauseReason>
  }>()

  function publish(next: Toast[]) {
    toasts = next
    listeners.forEach(listener => listener())
  }

  function stop(id: number) {
    clearTimeout(timers.get(id)?.handle)
    timers.delete(id)
  }

  function dismiss(id: number) {
    stop(id)
    publish(toasts.filter(toast => toast.id !== id))
  }

  function start(id: number) {
    const timer = timers.get(id)
    if (!timer) return
    timer.started = Date.now()
    timer.handle = setTimeout(() => dismiss(id), timer.remaining)
  }

  return {
    snapshot: () => toasts,
    subscribe(listener: () => void) {
      listeners.add(listener)
      return () => { listeners.delete(listener) }
    },
    notify(notice: Notice) {
      // The same message again restarts the one already showing instead of stacking a copy.
      const same = toasts.find(toast => toast.kind === notice.kind && toast.text === notice.text)
      if (same) {
        stop(same.id)
        if (duration[notice.kind]) {
          timers.set(same.id, { remaining: duration[notice.kind], started: 0, paused: new Set() })
          start(same.id)
        }
        publish(toasts.map(toast => toast.id === same.id ? { ...toast, ...notice, shown: Date.now() } : toast))
        return same.id
      }
      const id = ++nextId
      if (toasts.length === 3) stop(toasts[0].id)
      if (duration[notice.kind]) {
        timers.set(id, { remaining: duration[notice.kind], started: 0, paused: new Set() })
        start(id)
      }
      publish([...toasts.slice(-2), { ...notice, id, shown: Date.now() }])
      return id
    },
    dismiss,
    /** A page change closes errors shown before it; an error raised by the navigation itself stays. */
    dismissStaleErrors(age = 400) {
      const now = Date.now()
      const stale = toasts.filter(toast => toast.kind === 'error' && now - toast.shown > age)
      if (!stale.length) return
      stale.forEach(toast => stop(toast.id))
      publish(toasts.filter(toast => !stale.includes(toast)))
    },
    pause(id: number, reason: PauseReason, paused: boolean) {
      const timer = timers.get(id)
      if (!timer) return
      if (paused) {
        if (!timer.paused.size) {
          clearTimeout(timer.handle)
          timer.remaining = Math.max(0, timer.remaining - (Date.now() - timer.started))
        }
        timer.paused.add(reason)
      } else if (timer.paused.delete(reason) && !timer.paused.size) start(id)
    },
  }
}

const store = createToastStore()
export const notify = store.notify
export const dismissStaleErrors = store.dismissStaleErrors

export function Toasts() {
  const toasts = useSyncExternalStore(store.subscribe, store.snapshot)
  const [modal, setModal] = useState<HTMLDialogElement | null>(null)

  useEffect(() => {
    // Native dialogs make the header inert. Put the stack inside the active dialog while it is open.
    const update = () => setModal([...document.querySelectorAll<HTMLDialogElement>('dialog:modal')].at(-1) ?? null)
    document.addEventListener('toggle', update, true)
    const header = document.querySelector('.maintop')
    const root = document.documentElement
    const place = () => {
      root.style.setProperty('--pa-header-offset', Math.max(0, header?.getBoundingClientRect().bottom ?? 0) + 'px')
    }
    const observer = new ResizeObserver(place)
    if (header) observer.observe(header)
    window.addEventListener('scroll', place, { passive: true })
    place()
    return () => {
      document.removeEventListener('toggle', update, true)
      observer.disconnect()
      window.removeEventListener('scroll', place)
      root.style.removeProperty('--pa-header-offset')
    }
  }, [])

  useEffect(() => () => {
    for (const toast of store.snapshot()) {
      store.pause(toast.id, 'focus', false)
      store.pause(toast.id, 'pointer', false)
    }
  }, [modal])

  if (!toasts.length) return null
  const stack = (
    <div className="toast-stack">
      {toasts.map(({ id, kind, text, action }) => (
        <div key={id} className="note workspace-toast" data-kind={kind}
          onPointerEnter={() => store.pause(id, 'pointer', true)}
          onPointerLeave={() => store.pause(id, 'pointer', false)}
          onFocus={() => store.pause(id, 'focus', true)}
          onBlur={event => {
            if (!event.currentTarget.contains(event.relatedTarget)) store.pause(id, 'focus', false)
          }}>
          <div>
            <div role={kind === 'error' ? 'alert' : 'status'}>{text}</div>
            {action && ('href' in action
              ? <a href={action.href} target="_blank" rel="noreferrer">{action.label}</a>
              : <button type="button" className="btn ghost sm" onClick={() => { store.dismiss(id); action.onClick() }}>{action.label}</button>)}
          </div>
          <button type="button" className="btn ghost sm toast-dismiss" aria-label="Dismiss message" onClick={() => store.dismiss(id)}>
            <Icon name="close" />
          </button>
        </div>
      ))}
    </div>
  )
  return createPortal(stack, modal ?? document.body)
}
