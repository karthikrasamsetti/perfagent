import { describe, expect, it } from 'vitest'
import { type DiagnoseResult, diagnosisHtml, diffCounts, diffHtml, replyHtml, scriptDiff } from './verifyFix'

const base: DiagnoseResult = {
  script_id: 's1', plan_id: 'p1', from_plan: true, note: '', weakens: [],
  diagnosis: { kind: 'test', cause: 'The cart needs a product_id.', evidence: '"loc": ["body", "product_id"]', confidence: 'high',
    fix_title: 'Send product_id', instruction: 'In step "Open cart" add product_id', next_step: '' },
  proposal: { proposed: {}, changes: [{ label: 'Open cart: body field product_id added' }], errors: 0, explanation: '' },
}

describe('Verify fix', () => {
  it('offers to apply a test fix and shows the evidence', () => {
    const html = diagnosisHtml(base, 2)
    expect(html).toContain('The test needs a change')
    expect(html).toContain('data-verify-apply="2"')
    expect(html).toContain('Apply fix and verify again')
    expect(html).toContain('&quot;loc&quot;')
  })

  it('warns and asks again when the change makes the test less strict', () => {
    const html = diagnosisHtml({ ...base, weakens: ['It removes a step.'] }, 0)
    expect(html).toContain('less strict')
    expect(html).toContain('Apply anyway')
  })

  it('offers no apply button when the change blocks approval', () => {
    const html = diagnosisHtml({ ...base, proposal: { ...base.proposal!, errors: 1 } }, 0)
    expect(html).not.toContain('data-verify-apply')
    expect(html).toContain('data-verify-review')
  })

  it('says what to do when the site is broken, with no change to the test', () => {
    const html = diagnosisHtml({ ...base, proposal: null, diagnosis: { ...base.diagnosis, kind: 'app', instruction: '',
      next_step: 'Report the 500 to the team that owns the API.' } }, 0)
    expect(html).toContain('The site itself looks broken')
    expect(html).toContain('What to do:')
    expect(html).not.toContain('data-verify-apply')
  })

  it("shows an edited script's change as a diff, saved as a new version", () => {
    const before = 'const body = { qty: 1 }\ncheck(res)'
    const html = diagnosisHtml({ ...base, from_plan: false, proposal: null,
      script_proposal: { content: "const body = { qty: 1, product_id: 'p-1' }\ncheck(res)", summary: 'Sends product_id.', edits: 1 } },
    'smoke', before)
    expect(html).toContain('data-verify-apply="smoke"')
    expect(html).toContain('Save change and verify again')
    expect(html).toContain('1 added, 1 removed')
    expect(html).toContain('data-sign="add"')
    expect(html).not.toContain('data-verify-review')
    expect(html).not.toContain('What to do:')
    const weaker = diagnosisHtml({ ...base, proposal: null, weakens: ['It removes a check.'],
      script_proposal: { content: '', summary: '', edits: 1 } }, 0, before)
    expect(weaker).toContain('Save anyway')
    expect(weaker).toContain('It removes a check.')
  })

  it('escapes what the AI and the site wrote', () => {
    const html = diagnosisHtml({ ...base, diagnosis: { ...base.diagnosis, cause: '<img src=x onerror=alert(1)>' } }, 0)
    expect(html).not.toContain('<img')
    expect(replyHtml({ body: '<script>x</script>' })).not.toContain('<script>')
  })

  it('shows only the changed script lines with a little context', () => {
    const before = ['a', 'b', 'c', 'd', 'e', 'f', 'g'].join('\n')
    const after = ['a', 'b', 'c', 'D', 'e', 'f', 'g', 'h'].join('\n')
    const lines = scriptDiff(before, after, 1)
    expect(diffCounts(lines)).toEqual({ added: 2, removed: 1 })
    expect(lines[0]).toEqual({ sign: ' ', text: 'c' })
    expect(diffHtml(lines)).toContain('data-sign="add"')
    expect(scriptDiff('same', 'same')).toEqual([])
  })
})
