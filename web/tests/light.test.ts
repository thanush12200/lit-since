import { describe, expect, it } from 'vitest'
import table from '../../pipeline/grey_to_light.json'
import { greyOf, lightOf } from '../src/light'

const steps = table.steps as [grey: number, start: number][]

describe('light from grey', () => {
  it("agrees with NASA's own table", () => {
    steps.slice(0, -1).forEach(([grey, start], i) => {
      const end = steps[i + 1]![1]
      expect(lightOf(grey)).toBeGreaterThan(start - 0.12)
      expect(lightOf(grey)).toBeLessThan(end * 1.02 + 0.12)
    })
  })

  it('is not a straight line: grey 84 is not a third of grey 252', () => {
    expect(lightOf(84)).toBeCloseTo(2.35, 1)
    expect(lightOf(252)).toBeGreaterThan(35)
  })

  it('goes back to the same grey', () => {
    for (const grey of [7, 34, 84, 167, 255]) expect(greyOf(lightOf(grey))).toBeCloseTo(grey, 6)
  })
})
