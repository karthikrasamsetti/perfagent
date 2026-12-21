import { describe, expect, it } from 'vitest'
import { emptyRegion, loadFromLine, parseLabels, regionProblem, regionShares, type LoadRegion } from './loadRegions'

const region = (over: Partial<LoadRegion>): LoadRegion => ({ ...emptyRegion(), name: 'eu-west', github_runs_on: ['eu'], azure_pool: 'perf-eu', ...over })

describe('load regions', () => {
  it('accepts good regions and splits by weight', () => {
    const regions = [region({ weight: 2, machines: 2 }), region({ name: 'us-east' })]
    expect(regionProblem(regions, ['github', 'azure'])).toBe('')
    expect(regionShares(regions)).toEqual([
      { name: 'eu-west', machines: 2, percent: 67 },
      { name: 'us-east', machines: 1, percent: 33 },
    ])
    expect(loadFromLine(regions)).toBe('eu-west (2 machines), us-east (1 machine)')
  })

  it('refuses what the server refuses', () => {
    expect(regionProblem([region({ name: 'EU' })], [])).toMatch(/lowercase/)
    expect(regionProblem([region({ name: 'all' })], [])).toMatch(/reserved/)
    expect(regionProblem([region({}), region({})], [])).toMatch(/twice/)
    expect(regionProblem([region({ github_runs_on: ['${{ secrets.X }}'] })], [])).toMatch(/not a runner label/)
    expect(regionProblem([region({ github_runs_on: ['a', 'a'] })], [])).toMatch(/once only/)
    expect(regionProblem([region({ azure_pool: 'Microsoft-hosted' })], [])).toMatch(/Microsoft-hosted/)
    expect(regionProblem([region({ azure_pool: 'pool#1' })], [])).toMatch(/Azure does not allow/)
    expect(regionProblem([region({ github_runs_on: [] })], ['github'])).toMatch(/GitHub runner labels/)
    expect(regionProblem([region({ azure_pool: null })], ['azure'])).toMatch(/Azure agent pool/)
    expect(regionProblem([region({ weight: 11 })], [])).toMatch(/weight/)
    expect(regionProblem([region({ machines: 10 }), region({ name: 'b', machines: 10 }), region({ name: 'c' })], [])).toMatch(/20 machines/)
    expect(regionProblem(Array.from({ length: 6 }, (_, i) => region({ name: 'r' + i })), [])).toMatch(/at most 5/)
  })

  it('reads labels typed with commas or spaces', () => {
    expect(parseLabels(' self-hosted, eu-west  linux ')).toEqual(['self-hosted', 'eu-west', 'linux'])
    expect(parseLabels('')).toEqual([])
  })
})
