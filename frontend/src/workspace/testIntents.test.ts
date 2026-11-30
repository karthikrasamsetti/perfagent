import { describe, expect, it } from 'vitest'
import { INTENT_TEMPLATES, TEST_INTENTS, TEST_INTENT_ORDER, intentQuestion, intentTemplateText, isReplaceableRequirementText } from './testIntents'

const backendIntents = ['release', 'peak', 'breaking_point', 'spike', 'endurance', 'rate_limit', 'smoke']

describe('test intents', () => {
  it('covers every backend intent with a question, workload and templates', () => {
    expect([...TEST_INTENT_ORDER].sort()).toEqual([...backendIntents].sort())
    expect(Object.keys(INTENT_TEMPLATES).sort()).toEqual([...backendIntents].sort())
    for (const intent of TEST_INTENT_ORDER) {
      const info = TEST_INTENTS[intent]
      expect(info.id).toBe(intent)
      expect(info.question).toMatch(/\?$/)
      expect(info.whenToUse && info.reportAnswers && info.workloadSummary).toBeTruthy()
      expect(info.workload).toBeTruthy()
      expect(INTENT_TEMPLATES[intent].length).toBeGreaterThanOrEqual(2)
      expect(INTENT_TEMPLATES[intent].length).toBeLessThanOrEqual(4)
      expect(intentTemplateText(intent).trim()).not.toBe('')
    }
  })

  it('arrival-rate steps add up to the duration', () => {
    for (const intent of TEST_INTENT_ORDER) {
      const workload = TEST_INTENTS[intent].workload
      if (workload.kind === 'arrival-steps') {
        expect(workload.stages.reduce((sum, [duration]) => sum + duration, 0)).toBe(workload.duration)
      }
    }
  })

  it('fills the request rate or drops the line that needs one', () => {
    expect(intentTemplateText('peak', 125)).toContain('Sustains 125 req/s')
    expect(intentTemplateText('peak')).not.toContain('{rate}')
    expect(intentTemplateText('peak', null)).not.toContain('req/s')
  })

  it('only replaces empty text or an unchanged template', () => {
    expect(isReplaceableRequirementText('')).toBe(true)
    expect(isReplaceableRequirementText(intentTemplateText('spike'))).toBe(true)
    expect(isReplaceableRequirementText(intentTemplateText('peak', 40), intentTemplateText('peak', 40))).toBe(true)
    expect(isReplaceableRequirementText('Checkout returns an order ID')).toBe(false)
    expect(isReplaceableRequirementText(intentTemplateText('release') + '\nCheckout under 1 s')).toBe(false)
  })

  it('describes the question for known intents only', () => {
    expect(intentQuestion('smoke')).toBe('Does the journey work at all?')
    expect(intentQuestion('unknown')).toBe('')
    expect(intentQuestion(null)).toBe('')
  })
})
