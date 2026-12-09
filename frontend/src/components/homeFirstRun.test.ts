import { describe, expect, it } from 'vitest'
import { firstRunSteps } from './homeFirstRunModel'

const done = (projects: Parameters<typeof firstRunSteps>[0], hosted = false) =>
  Object.fromEntries(firstRunSteps(projects, hosted).map(step => [step.key, step.done]))

describe('first-run checklist', () => {
  it('counts only the tester’s own projects for project, test and run', () => {
    expect(done([{ project_id: 's', name: 'Sample shop', is_sample: true, tests: 1, last_run: {} }]))
      .toEqual({ sample: true, project: false, test: false, run: false })
    expect(done([{ project_id: 'a', name: 'Shop', tests: 2, last_run: null }]))
      .toEqual({ sample: false, project: true, test: true, run: false })
  })
  it('a real run also counts as having seen a finished test', () => {
    expect(done([{ project_id: 'a', name: 'Shop', tests: 1, last_run: { verdict: 'pass' } }]).sample).toBe(true)
  })
  it('hosted workspaces have no sample step', () => {
    expect(firstRunSteps([{ project_id: 'a', name: 'Shop' }], true).map(step => step.key)).toEqual(['project', 'test', 'run'])
  })
})
