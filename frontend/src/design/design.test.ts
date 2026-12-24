import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect, it } from 'vitest'
import { contrast, dark, palette, tints } from './tokens'
import { firstBreach, niceMax, traceGeometry, traceSummary } from './traceGeometry'

const tokensCss = readFileSync(fileURLToPath(new URL('../styles/tokens.css', import.meta.url)), 'utf8')
const designCss = readFileSync(fileURLToPath(new URL('./design.css', import.meta.url)), 'utf8')

const breaking = [{ load: 5, value: 82 }, { load: 10, value: 96 }, { load: 15, value: 141 }, { load: 20, value: 255 }, { load: 25, value: 410 }]

it('tokens.css declares every palette token with the value in tokens.ts', () => {
  const light = tokensCss.slice(0, tokensCss.indexOf(':root[data-theme="dark"]'))
  const darkCss = tokensCss.slice(tokensCss.indexOf(':root[data-theme="dark"]'))
  for (const swatch of palette) expect(light).toContain(`${swatch.token}: ${swatch.hex}`)
  for (const [name, { tint, text }] of Object.entries(tints)) {
    expect(light).toContain(`--pa-${name}-tint: ${tint}`)
    expect(light).toContain(`--pa-${name}-text: ${text}`)
  }
  for (const [name, hex] of Object.entries(dark)) expect(designCss).toContain(`--pa-${name}: ${hex}`)
  for (const name of ['paper', 'surface', 'rule', 'trace', 'pass', 'breach', 'caution', 'info'] as const) expect(darkCss).toContain(`--pa-${name}: ${dark[name]}`)
})

it('no other stylesheet declares tokens at :root', () => {
  const src = fileURLToPath(new URL('..', import.meta.url))
  const files = (readdirSync(src, { recursive: true }) as string[]).filter(path => path.endsWith('.css') && !path.endsWith('tokens.css'))
  expect(files.length).toBeGreaterThan(10)
  for (const path of files) {
    const css = readFileSync(join(src, path), 'utf8')
    const rootBlocks = css.replace(/\/\*[\s\S]*?\*\//g, '').match(/(^|[},])\s*:root(\[[^\]]*\])?\s*\{[^}]*\}/g) ?? []
    for (const block of rootBlocks) expect(block, path).not.toMatch(/--[\w-]+\s*:/)
  }
})

it('body and status text meet WCAG AA in light and dark', () => {
  const hex = (name: string) => palette.find(s => s.name === name)!.hex
  expect(contrast(hex('Ink'), hex('Paper'))).toBeGreaterThanOrEqual(7)
  expect(contrast(hex('Muted'), hex('Paper'))).toBeGreaterThanOrEqual(4.5)
  expect(contrast(hex('Muted'), hex('Surface'))).toBeGreaterThanOrEqual(4.5)
  expect(contrast('#ffffff', hex('Trace'))).toBeGreaterThanOrEqual(4.5)
  for (const { tint, text } of Object.values(tints)) expect(contrast(text, tint)).toBeGreaterThanOrEqual(4.5)
  expect(contrast(dark.ink, dark.paper)).toBeGreaterThanOrEqual(7)
  expect(contrast(dark.muted, dark.surface)).toBeGreaterThanOrEqual(4.5)
  expect(contrast(dark.paper, dark.trace)).toBeGreaterThanOrEqual(4.5)
})

it('chart lines stand out from the background they are drawn on', () => {
  const hex = (name: string) => palette.find(s => s.name === name)!.hex
  for (const line of ['Trace', 'Breach', 'Pass']) expect(contrast(hex(line), hex('Surface'))).toBeGreaterThanOrEqual(3)
  for (const line of [dark.trace, dark.breach, dark.pass]) expect(contrast(line, dark.surface)).toBeGreaterThanOrEqual(3)
})

it('public pages fill their main button with the action token, readable at AA', () => {
  const landingCss = readFileSync(fileURLToPath(new URL('../pages/landing.css', import.meta.url)), 'utf8')
  const fills = landingCss.split('\n').filter(line => line.includes('.public-primary') && line.includes('background'))
  expect(fills.length).toBeGreaterThan(0)
  for (const line of fills) expect(line).toMatch(/background: var\(--pa-action(-hover)?\)/)
  // Each theme's action fills are readable with that theme's text colour on them.
  const [lightCss, darkCss] = tokensCss.split(':root[data-theme="dark"]')
  for (const css of [lightCss, darkCss]) {
    const value = (name: string) => css.match(new RegExp(`--pa-${name}: (#[0-9a-f]{6})`))![1]
    for (const fill of [value('action'), value('action-hover')]) expect(contrast(value('on-action'), fill)).toBeGreaterThanOrEqual(4.5)
  }
})

it('rounds axis maxima to readable values', () => {
  expect(niceMax(0)).toBe(1)
  expect(niceMax(87)).toBe(100)
  expect(niceMax(240)).toBe(250)
  expect(niceMax(451)).toBe(500)
  expect(niceMax(1200)).toBe(2000)
})

it('finds the first stage over the requirement', () => {
  expect(firstBreach(breaking, 200)).toBe(3)
  expect(firstBreach(breaking, 500)).toBe(-1)
  expect(firstBreach(breaking, null)).toBe(-1)
  expect(firstBreach([{ load: 5, value: null }, { load: 10, value: 300 }], 200)).toBe(1)
})

it('splits the line at the breach and keeps it inside the plot', () => {
  const g = traceGeometry({ stages: breaking, limit: 200 })
  expect(g.points).toHaveLength(5)
  expect(g.points.map(p => p.breached)).toEqual([false, false, false, true, true])
  expect(g.heldPath.split('L')).toHaveLength(3)
  expect(g.breachPath.split('L')).toHaveLength(3)
  expect(g.limitY).not.toBeNull()
  for (const p of g.points) {
    expect(p.x).toBeGreaterThanOrEqual(g.plot.left)
    expect(p.x).toBeLessThanOrEqual(g.plot.right)
    expect(p.y).toBeGreaterThanOrEqual(g.plot.top)
    expect(p.y).toBeLessThanOrEqual(g.plot.bottom)
  }
  expect(g.points[3].y).toBeLessThan(g.limitY!)
  expect(g.xTicks.map(t => t.label)).toEqual(['5', '10', '15', '20', '25'])
})

it('reserves room for stages that have not run yet', () => {
  const g = traceGeometry({ stages: [{ load: 5, value: 70 }, { load: 10, value: null }], limit: 250 })
  expect(g.points).toHaveLength(1)
  expect(g.xTicks).toHaveLength(2)
  expect(g.breachPath).toBe('')
})

it('says what the chart shows in one sentence', () => {
  expect(traceSummary({ stages: breaking, limit: 200 }))
    .toBe('p95 stayed under 200 ms up to 15 req/s and reached 255 ms at 20 req/s.')
  expect(traceSummary({ stages: breaking.slice(0, 3), limit: 200 }))
    .toBe('p95 stayed under 200 ms at every stage up to 15 req/s.')
  expect(traceSummary({ stages: [{ load: 5, value: 300 }], limit: 200 }))
    .toBe('p95 was already over 200 ms at 5 req/s, reaching 300 ms.')
  expect(traceSummary({ stages: breaking.slice(0, 2) })).toBe('p95 went from 82 ms at 5 req/s to 96 ms at 10 req/s.')
  expect(traceSummary({ stages: [{ load: 5, value: 70 }, { load: 10, value: null }], limit: 250 }))
    .toBe('p95 stayed under 250 ms at every stage up to 5 req/s. 1 of 2 stages still to run.')
  expect(traceSummary({ stages: [] })).toBe('No measurements yet.')
})

it('motion.css animates only when reduced motion is not requested, and loops only live status', () => {
  const motionCss = readFileSync(fileURLToPath(new URL('../styles/motion.css', import.meta.url)), 'utf8')
  const start = motionCss.indexOf('@media (prefers-reduced-motion: no-preference)')
  expect(start).toBeGreaterThan(-1)
  const end = motionCss.indexOf('\n}\n', start)
  const outside = motionCss.slice(0, start) + motionCss.slice(end)
  expect(outside).not.toMatch(/animation:/)
  const loops = motionCss.split('\n').filter(line => line.includes('infinite'))
  expect(loops.length).toBe(1)
  expect(loops[0]).toContain('.running')
  expect(tokensCss).toMatch(/--pa-dur-1: \d+ms; --pa-dur-2: \d+ms; --pa-dur-3: \d+ms;/)
})
