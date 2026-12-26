import { describe, expect, it } from 'vitest'
import { END, passed, scene, SECONDS } from '../src/film'

describe('the opening', () => {
  it('lasts about six seconds', () => {
    expect(SECONDS).toBeGreaterThan(5)
    expect(SECONDS).toBeLessThan(7)
  })

  it('begins black: nothing has been passed yet', () => {
    for (const lat of [37, 28.6, 13, 8]) expect(passed(scene(0), lat, 78)).toBe(false)
    expect(scene(0).now).toBe(0)
  })

  it('follows the satellite, which crosses India from north to south at night', () => {
    const first = (lat: number, lon: number) => {
      for (let t = 0; t < SECONDS; t += 0.01) if (passed(scene(t), lat, lon)) return t
      return Infinity
    }
    const [delhi, hyderabad, kanyakumari] = [first(28.6, 77.2), first(17.4, 78.5), first(8.1, 77.5)]
    expect(delhi).toBeLessThan(hyderabad)
    expect(hyderabad).toBeLessThan(kanyakumari)
    expect(kanyakumari - delhi).toBeGreaterThan(1)
    // On its way south it also moves west. The line is square to the path, so its eastern end is ahead.
    expect(first(23, 88)).toBeLessThan(first(23, 70))
  })

  it('shows only the light of 2012 until the line has gone', () => {
    let gone = 0
    for (let t = 0; t < SECONDS; t += 0.02) if (!passed(scene(t), 5, 80)) gone = t
    expect(scene(gone).now).toBe(0)
  })

  it('then lights the white lamps, and ends with the light of today', () => {
    let last = 0
    for (let t = 0; t <= SECONDS; t += 0.02) {
      const { now } = scene(t)
      expect(now).toBeGreaterThanOrEqual(last)
      last = now
    }
    expect(scene(SECONDS)).toEqual(END)
    expect(scene(99)).toEqual(END)
    expect(END.now).toBe(1)
    expect(passed(END, -15, 40)).toBe(true)
  })
})
