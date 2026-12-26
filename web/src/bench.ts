import { type Camera, farthest, flight, nearest } from './camera'
import type { Screen } from './globe'
import { median } from './pace'

export const SECONDS = 20

interface Leg {
  name: string
  at(share: number): Camera
}

export interface Bench {
  /** The next camera, or null when the flight is over. */
  step(ms: number, scale: number): Camera | null
}

export interface Report {
  chip: string
  window: string
  ratio: number
  scale: number
  seconds: number
  perSecond: number
  middle: number
  slowest: number
  legs: { name: string; frames: number; middle: number; slowest: number }[]
}

/** The same way on every phone: the whole globe, India, Bihar, and the lamps of one town. */
export function legs(screen: Screen): Leg[] {
  const west: Camera = { lat: 18, lon: 66, distance: farthest(screen), lean: 27 }
  const east = { ...west, lon: 92 }
  const india = { ...west, lat: 24, lon: 82, distance: Math.min(12000, farthest(screen) / 2) }
  const bihar = { ...india, lat: 25.9, lon: 85.6, distance: nearest(screen) * 9 }
  const darbhanga = { ...bihar, lat: 26.15, lon: 85.9, distance: nearest(screen) * 1.3 }
  return [
    { name: 'globe', at: (share) => ({ ...west, lon: west.lon + (east.lon - west.lon) * share }) },
    { name: 'India', at: flight(east, india, screen).at },
    { name: 'Bihar', at: flight(india, bihar, screen).at },
    { name: 'town', at: flight(bihar, darbhanga, screen).at },
  ]
}

/** Flies for 20 seconds and tells how long the frames took. For tests on real phones: ?bench */
export function bench(screen: Screen, chip: () => string, done: (report: Report) => void = show): Bench {
  const way = legs(screen)
  const times: number[][] = way.map(() => [])
  let past = 0
  const round = (ms: number) => Math.round(ms * 10) / 10
  return {
    step(ms, scale) {
      past += ms / 1000
      const part = (past / SECONDS) * way.length
      const index = Math.floor(part)
      const leg = way[index]
      if (leg) {
        if (ms) times[index]!.push(ms)
        return leg.at(part - index)
      }
      const all = times.flat()
      done({
        chip: chip(),
        window: `${screen.width} x ${screen.height}`,
        ratio: globalThis.devicePixelRatio ?? 1,
        scale,
        seconds: round(past),
        perSecond: round(all.length / past),
        middle: round(median(all)),
        slowest: round(Math.max(...all)),
        legs: way.map(({ name }, i) => ({
          name,
          frames: times[i]!.length,
          middle: round(median(times[i]!)),
          slowest: round(Math.max(...times[i]!)),
        })),
      })
      return null
    },
  }
}

function show(report: Report) {
  Object.assign(window, { __bench: report })
  const text = document.createElement('pre')
  text.className = 'report'
  text.textContent = JSON.stringify(report, null, 1)
  document.body.append(text)
}
