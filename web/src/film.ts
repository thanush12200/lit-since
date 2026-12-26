/** What the globe shows at one moment. */
export interface Scene {
  /** How far the line of air at the horizon has come up, 0 to 1. */
  air: number
  /** The line of the satellite: its latitude at 80 E. Everything north of it has been seen. */
  line: number
  /** 0: the light of 2012-14. 1: the light of today. */
  now: number
  /** True while lamps come on one by one. A finger on the line of time fades all of them together. */
  sparks: boolean
}

export const SECONDS = 6.4

/** The end of the film, and the picture for everybody who sees no film. */
export const END: Scene = { air: 1, line: -90, now: 1, sparks: false }

// The satellites cross India from north to south at half past one at night (NASA's layer
// OrbitTracks_NOAA-20_Descending). To turn the line round, exchange the two latitudes.
const FROM = 58
const TO = -12
const PASS = [0.4, 4.1] as const // seconds
const WHITE = [4.2, 6.2] as const

/** 1 when the line moves to the south, -1 when it moves to the north. */
export const SOUTHWARD = Math.sign(FROM - TO)

/** For every km to the south they move a quarter of a km to the west. The line is square to that path. */
export const LEAN = 0.24

const between = (value: number, [first, last]: readonly [number, number]) =>
  Math.min(1, Math.max(0, (value - first) / (last - first)))

const soft = (share: number) => share * share * (3 - 2 * share)

export function scene(seconds: number): Scene {
  if (seconds >= SECONDS) return END
  return {
    air: soft(between(seconds, [0, 0.8])),
    line: FROM + (TO - FROM) * between(seconds, PASS),
    now: between(seconds, WHITE),
    sparks: true,
  }
}

/** Whether the satellite has seen a place already. The shader does the same. */
export function passed(at: Scene, lat: number, lon: number): boolean {
  return (lat + LEAN * (lon - 80) * Math.cos((lat * Math.PI) / 180) - at.line) * SOUTHWARD > 0
}
