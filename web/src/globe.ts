// The Earth as a ball, and a camera that looks at one place on it.
//
// Everything is counted from the place in the middle: e points east, n north and u up, and the
// radius of the globe is 1. The shader does the same sums (globe.frag), so a finger and a lamp
// always agree. Counting from the middle keeps the numbers small: 160 km above a town, a lamp
// must not jump by a pixel because a phone rounds.

export const EARTH = 6371 // km

const RAD = Math.PI / 180

/** Where the camera is: `distance` km away from a place, leaning back to the south by `tilt` degrees. */
export interface View {
  lat: number
  lon: number
  distance: number
  tilt: number
}

/** The window in CSS pixels. The place the camera looks at appears at x, y. `lens` is the focal length. */
export interface Screen {
  width: number
  height: number
  lens: number
  x: number
  y: number
}

export interface Place {
  lat: number
  lon: number
}

/** Size of one pixel at the place in the middle, in km. */
export const kmPerPixel = (view: View, screen: Screen): number => view.distance / screen.lens

export interface Spot {
  x: number
  y: number
  /** From the camera, in km. Negative when the place is behind it. */
  depth: number
}

/** Where a place appears. Ask `seen` first: places behind the horizon have a spot too. */
export function toScreen(view: View, screen: Screen, lat: number, lon: number): Spot {
  const [e, n, u] = local(view, lat, lon)
  const d = view.distance / EARTH
  const sin = Math.sin(view.tilt * RAD)
  const cos = Math.cos(view.tilt * RAD)
  const north = n + d * sin
  const up = u - d * cos
  const depth = north * sin - up * cos
  return {
    x: screen.x + (screen.lens * e) / depth,
    y: screen.y - (screen.lens * (north * cos + up * sin)) / depth,
    depth: depth * EARTH,
  }
}

/** The place under a pixel and its distance in km, or null when the pixel shows space. */
export function toPlace(view: View, screen: Screen, x: number, y: number): (Place & { depth: number }) | null {
  const right = (x - screen.x) / screen.lens
  const above = (screen.y - y) / screen.lens
  const d = view.distance / EARTH
  const sin = Math.sin(view.tilt * RAD)
  const cos = Math.cos(view.tilt * RAD)

  const a = 1 + right * right + above * above
  const b = d + cos - above * sin
  const c = d * d + 2 * d * cos
  const under = b * b - a * c
  if (under < 0 || b < 0) return null
  const t = c / (b + Math.sqrt(under))

  const e = t * right
  const n = t * above * cos + (t - d) * sin
  const u = 1 + (d - t) * cos + t * above * sin
  const sinLat = Math.sin(view.lat * RAD)
  const cosLat = Math.cos(view.lat * RAD)
  const x0 = u * cosLat - n * sinLat
  const ring = Math.hypot(x0, e)
  return {
    lat: view.lat + Math.asin(Math.max(-1, Math.min(1, n - (sinLat * e * e) / (ring + x0)))) / RAD,
    lon: view.lon + Math.atan2(e, x0) / RAD,
    depth: t * EARTH,
  }
}

/** False for places behind the horizon. */
export function seen(view: View, lat: number, lon: number): boolean {
  const [, n, u] = local(view, lat, lon)
  const d = view.distance / EARTH
  // Seen from the place, the camera has to stand above the ground.
  return -n * d * Math.sin(view.tilt * RAD) + (1 + u) * (1 + d * Math.cos(view.tilt * RAD)) > 1
}

/** How many pixels the horizon lies above the place in the middle. */
export function horizonAbove(view: View, screen: Screen): number {
  const d = view.distance / EARTH
  const down = Math.atan2(d * Math.sin(view.tilt * RAD), 1 + d * Math.cos(view.tilt * RAD))
  const radius = Math.hypot(1 + d * Math.cos(view.tilt * RAD), d * Math.sin(view.tilt * RAD))
  const looking = view.tilt * RAD - down
  return screen.lens * Math.tan(Math.asin(1 / radius) - looking)
}

/** East, north and up of a place, seen from the place in the middle. Up is 0 there. */
function local(view: View, lat: number, lon: number): [number, number, number] {
  const phi = lat * RAD
  const mid = view.lat * RAD
  const turn = (lon - view.lon) * RAD
  // 1 - cos, written so that nothing is lost when the turn is small
  const less = 2 * Math.sin(turn / 2) ** 2
  const e = Math.cos(phi) * Math.sin(turn)
  const n = Math.sin(phi - mid) + Math.sin(mid) * Math.cos(phi) * less
  const u = -2 * Math.sin((phi - mid) / 2) ** 2 - Math.cos(mid) * Math.cos(phi) * less
  return [e, n, u]
}
