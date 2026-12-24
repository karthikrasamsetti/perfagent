import { expect, it } from 'vitest'
import { settleFigures, sweepChart } from './motion'

/* Minimal stand-ins for elements: the helpers only use text, classes, style and dataset. */
function figure(text: string) {
  const classes = new Set<string>()
  return {
    textContent: text, style: { animationDelay: '' }, dataset: {} as Record<string, string>, offsetWidth: 0,
    classList: { add: (name: string) => classes.add(name), remove: (name: string) => classes.delete(name), has: (name: string) => classes.has(name) },
  }
}
const rootOf = (items: ReturnType<typeof figure>[]) => ({ querySelectorAll: () => items }) as unknown as ParentNode

it('settles figures once, stays still on an unchanged refresh, and flashes a changed value', () => {
  const first = [figure('120 ms'), figure('450')]
  settleFigures(rootOf(first), '.v', 'test-a')
  expect(first.map(item => item.classList.has('pa-settle'))).toEqual([true, true])
  expect(first[1].style.animationDelay).toBe('40ms')

  const same = [figure('120 ms'), figure('450')]
  settleFigures(rootOf(same), '.v', 'test-a')
  expect(same.some(item => item.classList.has('pa-settle') || item.classList.has('pa-changed'))).toBe(false)

  const changed = [figure('140 ms'), figure('450')]
  settleFigures(rootOf(changed), '.v', 'test-a')
  expect(changed[0].classList.has('pa-changed')).toBe(true)
  expect(changed[1].classList.has('pa-changed')).toBe(false)
})

it('leaves placeholders without figures alone', () => {
  const empty = [figure('—')]
  settleFigures(rootOf(empty), '.v', 'test-b')
  expect(empty[0].classList.has('pa-settle')).toBe(false)
})

it('does nothing for a chart that is not an element', () => {
  expect(() => sweepChart(null, 'p95|1,2,3')).not.toThrow()
})
