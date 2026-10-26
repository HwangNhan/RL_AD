import { expect, it } from 'vitest'
import { truncate4 } from '../utils/display'

it.each([
  [93, '93.0000'], [85.0333999, '85.0333'], [-1.2345999, '-1.2345'],
  [-0, '0.0000'], [-0.00001, '0.0000'], [1e-7, '0.0000'],
  ['1.230000', '1.2300'], ['1.23459e2', '123.4590'],
])('truncates %s without rounding', (value, expected) => {
  expect(truncate4(value)).toBe(expected)
})
