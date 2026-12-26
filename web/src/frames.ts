import type { Camera } from './camera'
import { horizonAbove, type Screen, toScreen } from './globe'

export type Name = 'start' | 'down' | 'low'

/** Pixels at the bottom of the window that belong to the words and the line of time. */
export const CONTROLS = 140
/** Free pixels between them and India. */
export const GAP = 12
/** Whether the words stand below India. In a wide window they stand beside it. style.css has the same rule. */
export const below = (width: number, height: number): boolean => width < 1.3 * height
/** Where the words of a wide window end, with the gap. */
export const beside = (width: number): number => 22 + Math.min(380, 0.48 * width) + GAP

type Point = [lat: number, lon: number]

interface Pose {
  camera: Camera
  /** Places that touch the left, the right and the lower edge of the picture. */
  west: Point
  east: Point
  south: Point
  /** The upper edge: a place, or the horizon. */
  north: Point | 'horizon'
  /** The least space above, as a share of the height. */
  above: number
}

const GUJARAT: Point = [23.7, 68.1]
const ARUNACHAL: Point = [28.2, 97.4]
const KANYAKUMARI: Point = [8.07, 77.55]
const KASHMIR: Point = [37.1, 74.5]

const india = { west: GUJARAT, east: ARUNACHAL, south: KANYAKUMARI }

const TALL: Record<Name, Pose> = {
  // 12,000 km above 8 N 82 E, aimed at 26 N
  start: { camera: { lat: 26, lon: 82, distance: 12469, lean: 27.07 }, ...india, north: 'horizon', above: 0.05 },
  down: { camera: { lat: 22.5, lon: 82.3, distance: 8000, lean: 0 }, ...india, north: KASHMIR, above: 0.03 },
  low: {
    camera: { lat: 18, lon: 80, distance: 2900, lean: 56 },
    west: [19, 72.6], // Mumbai
    east: [17.6, 83.4], // Visakhapatnam
    south: KANYAKUMARI,
    north: 'horizon',
    above: 0.1,
  },
}

const WIDE: Record<Name, Pose> = {
  start: { camera: { lat: 22, lon: 82, distance: 6200, lean: 45 }, ...india, north: 'horizon', above: 0.07 },
  down: { camera: { lat: 22.5, lon: 82.3, distance: 8000, lean: 0 }, ...india, north: KASHMIR, above: 0.03 },
  low: { camera: { lat: 19, lon: 80, distance: 3000, lean: 62 }, ...india, north: 'horizon', above: 0.16 },
}

/** Where the edges of a view lie: pixels from the middle, for a lens of 1 pixel. */
export function edges(name: Name, tall: boolean) {
  const { camera, west, east, south, north, above } = (tall ? TALL : WIDE)[name]
  const unit: Screen = { width: 1, height: 1, lens: 1, x: 0, y: 0 }
  const view = { ...camera, tilt: camera.lean } // the tilt does not depend on the lens here: all poses are near
  return {
    camera,
    above,
    left: toScreen(view, unit, ...west).x,
    right: toScreen(view, unit, ...east).x,
    top: north === 'horizon' ? -horizonAbove(view, unit) : toScreen(view, unit, ...north).y,
    bottom: toScreen(view, unit, ...south).y,
  }
}

/** The camera and the lens for a view, so that its edges fit into the window. */
export function frame(name: Name, width: number, height: number): { camera: Camera; screen: Screen } {
  const { camera, above, left, right, top, bottom } = edges(name, width < height)
  const under = below(width, height)
  const room = height * (1 - above) - (under ? CONTROLS + GAP : 0.05 * height)
  const lens = Math.min((0.92 * width) / (right - left), room / (bottom - top))
  const rest = room - lens * (bottom - top)
  const middle = 0.51 * width - (lens * (left + right)) / 2
  const x = under ? middle : Math.max(middle, Math.min(beside(width) - lens * left, 0.97 * width - lens * right))
  const y = above * height + 0.78 * rest - lens * top
  return { camera, screen: { width, height, lens, x, y } }
}
