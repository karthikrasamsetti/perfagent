import { expect, it } from 'vitest'
import { EMPTY_BRANDING, accentProblem, brandingPath, brandingText, contrastRatio, logoProblem } from './reportBranding'

it('measures contrast as the server does', () => {
  expect(contrastRatio('#000000')).toBeCloseTo(21, 5)
  expect(contrastRatio('#ffffff')).toBeCloseTo(1, 5)
  expect(contrastRatio('#1b2a4a')).toBeGreaterThan(12)
})

it('explains an accent that cannot be read on white', () => {
  expect(accentProblem('')).toBe('')
  expect(accentProblem(' #1F4E9C ')).toBe('')
  expect(accentProblem('blue')).toBe('Use a colour like #1f4e9c.')
  expect(accentProblem('#ffcc00')).toMatch(/^This colour is too light to read on white \(1\.\d:1\)/)
})

it('refuses logos the server would refuse', () => {
  expect(logoProblem({ size: 2_000, type: 'image/png' })).toBe('')
  expect(logoProblem({ size: 2_000, type: 'image/jpeg' })).toBe('')
  expect(logoProblem({ size: 2_000, type: 'image/svg+xml' })).toBe('Use a PNG or JPEG file.')
  expect(logoProblem({ size: 100_001, type: 'image/png' })).toMatch(/over 100 KB/)
})

it('sends only the text fields and escapes the project id', () => {
  expect(brandingPath('a/b')).toBe('/api/projects/a%2Fb/report-branding')
  const logo = { type: 'image/png', width: 1, height: 1, data_url: 'data:image/png;base64,x' }
  expect(brandingText({ ...EMPTY_BRANDING, company_name: 'Acme', logo })).toEqual({
    company_name: 'Acme', prepared_by: '', client_name: '', footer: '', accent: '',
  })
})
