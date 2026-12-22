import { describe, expect, it } from 'vitest'
import { emptyFieldProblem } from './PipelineDemo'

describe('emptyFieldProblem', () => {
  it('names a field that holds only spaces instead of doing nothing (QA D-10)', () => {
    expect(emptyFieldProblem({ provider: 'Jenkins', project: '   ', pipeline: 'perf' })).toBe('Enter the organization / repository.')
    expect(emptyFieldProblem({ provider: 'Jenkins', project: 'team/app', pipeline: 'perf' })).toBe('')
  })
})
