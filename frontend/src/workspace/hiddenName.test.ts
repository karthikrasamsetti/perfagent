import { expect, it } from 'vitest'
import { hiddenNameFrom } from './reviewModel'

const VALUE = 'That looks like the value itself. Type only a name, such as BOT_BYPASS, and put the value in .env where the test runs.'

it('turns a typed name into a hidden-value name', () => {
  expect(hiddenNameFrom('bot bypass')).toEqual({ name: 'PERF_FILL_BOT_BYPASS' })
  expect(hiddenNameFrom('PERF_FILL_SHOP_PASSWORD')).toEqual({ name: 'PERF_FILL_SHOP_PASSWORD' })
  expect(hiddenNameFrom('shop-password')).toEqual({ name: 'PERF_FILL_SHOP_PASSWORD' })
  expect(hiddenNameFrom('')).toEqual({ name: '' })
})

it('refuses text that looks like the secret value instead of keeping it in the plan (QA B-10)', () => {
  expect(hiddenNameFrom('super secret value 123')).toEqual({ error: VALUE })
  expect(hiddenNameFrom('shop password!')).toEqual({ error: VALUE })
  expect(hiddenNameFrom('cf-bypass=4f9a8b7c6d5e')).toEqual({ error: VALUE })
  expect(hiddenNameFrom('a8F3kQ9zL2mX7pR4tY6w')).toEqual({ error: VALUE })
})
