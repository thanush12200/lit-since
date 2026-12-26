import { describe, expect, it } from 'vitest'
import { Pace, STEPS } from '../src/pace'

/** Plays frames to the pace, as slow as `cost` says for the resolution of the moment. */
function play(pace: Pace, frames: number, cost: (scale: number) => number) {
  for (let i = 0; i < frames; i++) pace.frame(cost(pace.scale))
}

describe('the resolution', () => {
  it('stays full on a phone that keeps up', () => {
    const pace = new Pace()
    play(pace, 600, () => 16.7)
    expect(pace.scale).toBe(1)
  })

  it('goes down step by step until the phone keeps up', () => {
    const pace = new Pace()
    play(pace, 600, (scale) => Math.max(16.7, 40 * scale * scale))
    expect(pace.scale).toBeLessThan(1)
    expect(pace.scale).toBeGreaterThan(STEPS.at(-1)!)
    expect(40 * pace.scale ** 2).toBeLessThan(23)
  })

  it('does not give up early on a screen that shows a picture every 16.7 ms and not in between', () => {
    const shown = (ms: number) => Math.ceil(ms / 16.7) * 16.7
    const pace = new Pace()
    play(pace, 600, (scale) => shown(30 * scale * scale))
    expect(shown(30 * pace.scale ** 2)).toBeCloseTo(16.7, 5)
  })

  it('never goes lower than the last step', () => {
    const pace = new Pace()
    play(pace, 5000, (scale) => 400 * scale * scale)
    expect(pace.scale).toBe(STEPS.at(-1))
  })

  it('goes back when fewer pixels do not help, as in the low power mode of an iPhone', () => {
    const pace = new Pace()
    play(pace, 600, () => 33.3)
    expect(pace.scale).toBe(1)
  })

  it('does not care about one slow frame while a picture is loading', () => {
    const pace = new Pace()
    for (let i = 0; i < 600; i++) pace.frame(i % 12 === 0 ? 120 : 16.7)
    expect(pace.scale).toBe(1)
  })

  it('tells when it has changed, so that the canvas is changed only then', () => {
    const pace = new Pace()
    let changes = 0
    for (let i = 0; i < 600; i++) if (pace.frame(40 * pace.scale ** 2)) changes++
    expect(changes).toBe(STEPS.indexOf(pace.scale))
  })
})
