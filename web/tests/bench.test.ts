import { describe, expect, it } from 'vitest'
import { bench, legs, SECONDS } from '../src/bench'
import { nearest, viewOf } from '../src/camera'
import { frame } from '../src/frames'

const { screen } = frame('start', 390, 844)

describe('the flight that measures a phone', () => {
  it('takes 20 seconds and ends with a report', () => {
    let report: ReturnType<typeof JSON.parse> = null
    const flight = bench(screen, () => 'test chip', (result) => (report = result))
    let frames = 0
    for (let ms = 0; frames < 5000; frames++, ms = frames % 50 === 0 ? 50 : 16) if (!flight.step(ms, 1)) break
    expect(report.seconds).toBeCloseTo(SECONDS, 0)
    expect(report.chip).toBe('test chip')
    expect(report.middle).toBe(16)
    expect(report.slowest).toBe(50)
    expect(report.legs.map((leg: { name: string }) => leg.name)).toEqual(['globe', 'India', 'Bihar', 'town'])
    expect(report.legs.every((leg: { frames: number }) => leg.frames > 200)).toBe(true)
  })

  it('shows what is hard to draw: the whole globe at first, single lamps at last', () => {
    const way = legs(screen)
    const first = way[0]!.at(0)
    const last = way.at(-1)!.at(1)
    expect(viewOf(first, screen).tilt).toBeCloseTo(0, 3)
    expect(last.distance).toBeLessThan(nearest(screen) * 1.6)
  })

  it('never jumps between two parts', () => {
    const way = legs(screen)
    for (let i = 1; i < way.length; i++) {
      const [end, start] = [way[i - 1]!.at(1), way[i]!.at(0)]
      expect(start.lat).toBeCloseTo(end.lat, 6)
      expect(start.lon).toBeCloseTo(end.lon, 6)
      expect(start.distance / end.distance).toBeCloseTo(1, 6)
    }
  })
})
