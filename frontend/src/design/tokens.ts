/* PerfAgent design tokens: the single source for colour values.
   styles/theme.css declares the same values as CSS custom properties; a test keeps them in step. */

export interface Swatch { name: string; token: string; hex: string; role: string }

export const palette: Swatch[] = [
  { name: 'Ink', token: '--pa-ink', hex: '#172330', role: 'Text, dark surfaces, chart axes' },
  { name: 'Muted', token: '--pa-muted', hex: '#54606e', role: 'Secondary text and labels' },
  { name: 'Paper', token: '--pa-paper', hex: '#f5f7f9', role: 'App background' },
  { name: 'Surface', token: '--pa-surface', hex: '#ffffff', role: 'Panels and tables' },
  { name: 'Rule', token: '--pa-rule', hex: '#d8dfe6', role: 'Dividers, table rules, chart grid' },
  { name: 'Trace', token: '--pa-trace', hex: '#5b45e0', role: 'Next action, the measured line, focus' },
  { name: 'Pass', token: '--pa-pass', hex: '#17804b', role: 'Met, ready, healthy' },
  { name: 'Breach', token: '--pa-breach', hex: '#c2312f', role: 'Not met, blocked, failed' },
  { name: 'Caution', token: '--pa-caution', hex: '#a86312', role: 'Not enough evidence, needs attention' },
  { name: 'Info', token: '--pa-info', hex: '#2f6fb5', role: 'Running, neutral notices' },
]

/* Each status has a light tint for backgrounds and a deep shade for text on that tint. */
export const tints: Record<string, { tint: string; text: string }> = {
  trace: { tint: '#efedfd', text: '#4130b8' },
  pass: { tint: '#e5f3eb', text: '#0f5f37' },
  breach: { tint: '#fbeaea', text: '#962220' },
  caution: { tint: '#fbf1e3', text: '#734208' },
  info: { tint: '#e8f0f9', text: '#1d5190' },
}

export const dark = {
  ink: '#e6ebf0', muted: '#a5b0bc', paper: '#10171f', surface: '#18222d', rule: '#2c3a48',
  trace: '#9d8ffa', pass: '#4cc48a', breach: '#f08080', caution: '#e0a75a', info: '#79aee8',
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
