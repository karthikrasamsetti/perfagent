import { expect, it } from 'vitest'
import { checkMonitoringUrl, isSecretParameter } from './monitoringUrl'

const refused = (value: string) => 'error' in checkMonitoringUrl(value)

it('refuses dashboard links that carry an access token (QA D-9)', () => {
  expect(refused('https://grafana.example.com/d/x?auth_token=SECRET123')).toBe(true)
  expect(refused('https://grafana.example.com/d/x?orgId=1&apiKey=abc')).toBe(true)
  expect(refused('https://kibana.example.com/app#/view?access_token=abc')).toBe(true)
  expect(refused('https://app.datadoghq.com/dash?token=abc')).toBe(true)
  expect(refused('https://s3.example.com/x?X-Amz-Signature=abc')).toBe(true)
  const check = checkMonitoringUrl('https://grafana.example.com/d/x?auth_token=SECRET123')
  expect('error' in check && check.error).toContain('auth_token')
  expect('error' in check && check.error).not.toContain('SECRET123')
})

it('keeps ordinary dashboard links', () => {
  for (const value of [
    'https://grafana.example.com/d/abc/checkout?orgId=1&from=now-6h&to=now&var-env=prod&refresh=30s',
    'https://app.datadoghq.com/dashboard/abc-def?from_ts=1&to_ts=2&live=true',
    'https://kibana.example.com/app/dashboards#/view/abc?_g=(time:(from:now-15m))',
    'http://localhost:3000/d/x',
  ]) {
    expect(refused(value), value).toBe(false)
  }
  expect(isSecretParameter('panelId')).toBe(false)
  expect(isSecretParameter('viewPanel')).toBe(false)
})

it('still refuses other schemes and embedded logins', () => {
  expect(refused('javascript:alert(1)')).toBe(true)
  expect(refused('https://user:pw@grafana.example.com/d/x')).toBe(true)
  expect(refused('not a url')).toBe(true)
})
