/* PerfAgent design tokens: the colour values in styles/tokens.css, for the design-system page
   and the contrast tests. Light is Bench, dark is Scope; a test keeps the two files in step. */

export interface Swatch { name: string; token: string; hex: string; role: string }

export const palette: Swatch[] = [
  { name: 'Ink', token: '--pa-ink', hex: '#16191c', role: 'Text, chart limit line' },
  { name: 'Muted', token: '--pa-muted', hex: '#565a5f', role: 'Secondary text and labels' },
  { name: 'Paper', token: '--pa-paper', hex: '#f2f4f7', role: 'App background' },
  { name: 'Surface', token: '--pa-surface', hex: '#ffffff', role: 'Panels and tables' },
  { name: 'Rule', token: '--pa-rule', hex: '#dde1e6', role: 'Card edges and inputs' },
  { name: 'Frame', token: '--pa-frame', hex: '#0f1317', role: 'Sidebar and status bar' },
  { name: 'Trace', token: '--pa-trace', hex: '#067976', role: 'Next action, the measured line, selection, focus' },
  { name: 'Pass', token: '--pa-pass', hex: '#139948', role: 'Met, ready, healthy' },
  { name: 'Breach', token: '--pa-breach', hex: '#cd4b47', role: 'Not met, blocked, failed' },
  { name: 'Caution', token: '--pa-caution', hex: '#a86a00', role: 'Not enough evidence, needs attention' },
  { name: 'Info', token: '--pa-info', hex: '#3a6ea5', role: 'Running, neutral notices' },
]

/* Each status has a light tint for backgrounds and a deep shade for text on that tint. */
export const tints: Record<string, { tint: string; text: string }> = {
  trace: { tint: '#e3f4f3', text: '#036966' },
  pass: { tint: '#e2f6e7', text: '#00672d' },
  breach: { tint: '#ffedeb', text: '#90302e' },
  caution: { tint: '#fdf1dc', text: '#7a5103' },
  info: { tint: '#e8f0f8', text: '#24507f' },
}

/* Scope: the dark theme. The trace is the scope's yellow channel. */
export const dark = {
  ink: '#e8edf4', muted: '#a3a8ae', paper: '#0f1317', surface: '#161a1e', rule: '#33373c',
  trace: '#e8c547', pass: '#43b966', breach: '#f2716a', caution: '#f0883e', info: '#79aee8',
}

function channel(value: number): number {
  const c = value / 255
  return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
}

export function luminance(hex: string): number {
  const v = hex.replace('#', '')
  const [r, g, b] = [0, 2, 4].map(i => parseInt(v.slice(i, i + 2), 16))
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)
}

/** WCAG contrast ratio between two colours, from 1 to 21. */
export function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

export const hexOf = (name: string) => palette.find(s => s.name === name)!.hex
