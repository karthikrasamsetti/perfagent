/* Motion helpers for the workspace (see styles/motion.css and docs/development/ui-rules.md, Motion).
   Values in the page are always final: tests, screen readers and copy see the real figure at once.
   Motion is only a class that replays an animation. */

const shown = new Map<string, string>()

const reducedMotion = () => typeof window !== 'undefined' && Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)

function replay(element: HTMLElement, className: string) {
  element.classList.remove(className)
  void element.offsetWidth
  element.classList.add(className)
}

/** Figures settle in the first time they appear in a scope and flash once when their value changes.
 *  A re-render with the same value stays still, so refreshes do not twitch. */
export function settleFigures(root: ParentNode | null, selector: string, scope: string) {
  if (!root) return
  root.querySelectorAll<HTMLElement>(selector).forEach((element, index) => {
    const key = scope + '#' + index
    const text = element.textContent?.trim() ?? ''
    const before = shown.get(key)
    shown.set(key, text)
    if (reducedMotion() || before === text || !/\d/.test(text)) return
    if (before === undefined) {
      element.style.animationDelay = index * 40 + 'ms'
      replay(element, 'pa-settle')
    } else {
      element.style.animationDelay = ''
      replay(element, 'pa-changed')
    }
  })
}

/** A chart sweeps in from left to right when the data it shows changes: a new metric or new runs.
 * Not on its first draw (the page loads with the chart whole, so screenshots and first looks are
 * complete) and not on resize or theme redraws, which keep the same signature. */
export function sweepChart(canvas: Element | null, signature: string) {
  if (typeof HTMLElement === 'undefined' || !(canvas instanceof HTMLElement) || canvas.dataset.paSweep === signature) return
  const first = canvas.dataset.paSweep === undefined
  canvas.dataset.paSweep = signature
  if (!first && !reducedMotion()) replay(canvas, 'pa-sweep')
}
