import { EARTH, kmPerPixel, type Place, type Screen, toPlace, type View } from './globe'

/** What a person changes with a finger. The tilt follows from the distance, see `viewOf`. */
export interface Camera {
  lat: number
  lon: number
  /** From the place in the middle, in km. */
  distance: number
  /** How far the camera leans back when it is near, in degrees. */
  lean: number
}

const CLOSEST = 40 // km across the shorter side of the window
const GLOBE = 0.46 // radius of the whole globe, as a share of the shorter side
const LEANS = 0.32 // from this share of the farthest distance on, the camera moves over the middle

// The lights are known from 40 to 125 E and from 15 S to 60 N. The middle stays well inside.
const SOUTH = -8
const NORTH = 50
const WEST = 54
const EAST = 112

const clamp = (value: number, least: number, most: number) => Math.min(most, Math.max(least, value))

const shorter = (screen: Screen) => Math.min(screen.width, screen.height)

export const nearest = (screen: Screen): number => (CLOSEST * screen.lens) / shorter(screen)

/** From here the whole globe is in the window. */
export function farthest(screen: Screen): number {
  const angle = Math.atan((GLOBE * shorter(screen)) / screen.lens)
  return EARTH / Math.sin(angle) - EARTH
}

export function limit(camera: Camera, screen: Screen): Camera {
  return {
    lat: clamp(camera.lat, SOUTH, NORTH),
    lon: clamp(camera.lon, WEST, EAST),
    distance: clamp(camera.distance, nearest(screen), farthest(screen)),
    lean: camera.lean,
  }
}

/** Near the ground the camera keeps its lean. On the way out to the whole globe it ends straight above. */
export function viewOf(camera: Camera, screen: Screen): View {
  const far = farthest(screen)
  const out = clamp(Math.log(camera.distance / (far * LEANS)) / Math.log(1 / LEANS), 0, 1)
  const tilt = camera.lean * (1 - out * out * (3 - 2 * out))
  return { lat: camera.lat, lon: camera.lon, distance: camera.distance, tilt }
}

/** Turns the globe until a place lies under the finger. */
export function dragTo(camera: Camera, screen: Screen, place: Place, x: number, y: number): Camera {
  let next = camera
  for (let i = 0; i < 8; i++) {
    const under = toPlace(viewOf(next, screen), screen, x, y)
    if (!under) break
    // At the edge of the globe a pixel is many degrees wide. Small steps keep it from jumping.
    const lat = clamp(place.lat - under.lat, -2, 2)
    const lon = clamp(place.lon - under.lon, -2, 2)
    next = limit({ ...next, lat: next.lat + lat, lon: next.lon + lon }, screen)
    if (Math.abs(lat) + Math.abs(lon) < 1e-9) break
  }
  return next
}

/** Moves closer by a factor. The place under the finger stays where it is. */
export function zoomAt(camera: Camera, screen: Screen, factor: number, x: number, y: number): Camera {
  const place = toPlace(viewOf(camera, screen), screen, x, y)
  const next = limit({ ...camera, distance: camera.distance / factor }, screen)
  if (next.distance === camera.distance || !place) return next
  return dragTo(next, screen, place, x, y)
}

/** After the finger leaves, the globe turns on a little. */
export class Glide {
  private notes: { lat: number; lon: number; time: number }[] = []
  private speed = { lat: 0, lon: 0 } // degrees per millisecond

  note(camera: Camera, time: number): void {
    this.notes.push({ lat: camera.lat, lon: camera.lon, time })
    this.notes = this.notes.filter((note) => time - note.time < 100)
  }

  /** False when the finger had come to rest. */
  start(time: number): boolean {
    const [first, last] = [this.notes[0], this.notes.at(-1)]
    this.notes = []
    if (!first || !last || last.time === first.time || time - last.time > 60) return false
    const past = last.time - first.time
    this.speed = { lat: (last.lat - first.lat) / past, lon: (last.lon - first.lon) / past }
    return true
  }

  /** The next camera, or null when the globe has come to rest. */
  step(camera: Camera, screen: Screen, ms: number): Camera | null {
    const slower = Math.exp(-ms / 325)
    this.speed = { lat: this.speed.lat * slower, lon: this.speed.lon * slower }
    const km = Math.hypot(this.speed.lat, this.speed.lon * Math.cos((camera.lat * Math.PI) / 180)) * 111.2
    if ((km * 1000) / kmPerPixel(viewOf(camera, screen), screen) < 5) return null // pixels per second
    return limit({ ...camera, lat: camera.lat + this.speed.lat * ms, lon: camera.lon + this.speed.lon * ms }, screen)
  }
}

export interface Flight {
  /** The camera after a share of the way, from 0 to 1. */
  at(share: number): Camera
  /** How long the way feels: 1 is about a factor of 4 in distance, or one window to the side. */
  length: number
}

/**
 * The calmest way from one camera to another: up, across and down at once, always at the same speed on
 * the screen. The curve is from van Wijk and Nuij, "Smooth and efficient zooming and panning", 2003.
 */
export function flight(from: Camera, to: Camera, screen: Screen): Flight {
  const RHO = Math.SQRT2
  const scale = shorter(screen) / screen.lens
  const [w0, w1] = [from.distance * scale, to.distance * scale]
  const across = Math.hypot(to.lat - from.lat, (to.lon - from.lon) * Math.cos(((to.lat + from.lat) * Math.PI) / 360)) * 111.2

  let length: number
  let way: (s: number) => [moved: number, width: number]
  if (across < w0 * 1e-6) {
    length = Math.abs(Math.log(w1 / w0)) / RHO
    way = (s) => [0, w0 * Math.exp(Math.sign(w1 - w0) * RHO * s)]
  } else {
    const start = (w: number, sign: number) => {
      const b = (w1 * w1 - w0 * w0 + sign * RHO ** 4 * across * across) / (2 * w * RHO ** 2 * across)
      return Math.log(Math.sqrt(b * b + 1) - b)
    }
    const [r0, r1] = [start(w0, 1), start(w1, -1)]
    length = (r1 - r0) / RHO
    way = (s) => [
      ((w0 / RHO ** 2) * (Math.cosh(r0) * Math.tanh(RHO * s + r0) - Math.sinh(r0))) / across,
      (w0 * Math.cosh(r0)) / Math.cosh(RHO * s + r0),
    ]
  }
  return {
    length,
    at(share) {
      const [moved, width] = way(share * length)
      return {
        lat: from.lat + (to.lat - from.lat) * moved,
        lon: from.lon + (to.lon - from.lon) * moved,
        distance: width / scale,
        lean: from.lean + (to.lean - from.lean) * share,
      }
    },
  }
}
