import { type Screen, toPlace, type View } from './globe'

/** How the map of India is cut into tiles, as in map.json. */
export interface Grid {
  size: number
  columns: number
  rows: number
  west: number
  north: number
  /** Width and height of a tile. */
  degrees: number
  /** Tiles without any light. They have no file. */
  empty: string[]
}

/** Below this many km per pixel of the glass, the picture of all of India is too coarse. */
const SHARP_ENOUGH = 0.6
const STEP = 24 // CSS pixels between two looks at the window
const AROUND = 48 // and this far outside of it, for the next move of the finger

/** The tiles a view needs, "row-column", the ones near the middle first. `ratio`: pixels of the glass per CSS pixel. */
export function wanted(view: View, screen: Screen, grid: Grid, ratio: number): string[] {
  if (view.distance * Math.cos((view.tilt * Math.PI) / 180) > SHARP_ENOUGH * screen.lens * ratio) return []
  const found = new Map<string, number>()
  for (let y = -AROUND; y <= screen.height + AROUND; y += STEP) {
    for (let x = -AROUND; x <= screen.width + AROUND; x += STEP) {
      const place = toPlace(view, screen, x, y)
      if (!place || place.depth > SHARP_ENOUGH * screen.lens * ratio) continue
      const row = Math.floor((grid.north - place.lat) / grid.degrees)
      const column = Math.floor((place.lon - grid.west) / grid.degrees)
      if (row < 0 || column < 0 || row >= grid.rows || column >= grid.columns) continue
      const name = `${row}-${column}`
      const far = Math.hypot(x - screen.x, y - screen.y)
      if (far < (found.get(name) ?? Infinity)) found.set(name, far)
    }
  }
  for (const name of grid.empty) found.delete(name)
  return [...found].sort((a, b) => a[1] - b[1]).map(([name]) => name)
}

/** Remembers which tile lies in which layer of the texture. The one that was not seen for longest goes first. */
export class Shelf {
  private readonly places = new Map<string, number>() // the tile that was seen last comes last
  private readonly size: number

  constructor(size: number) {
    this.size = size
  }

  find(name: string): number | undefined {
    return this.places.get(name)
  }

  look(names: readonly string[]): void {
    for (const name of names) {
      const place = this.places.get(name)
      if (place === undefined) continue
      this.places.delete(name)
      this.places.set(name, place)
    }
  }

  /** A place for a new tile, or undefined when all places are needed for `keep`. */
  put(name: string, keep: readonly string[]): number | undefined {
    let place: number | undefined = this.places.size
    if (this.places.size >= this.size) {
      const old = [...this.places.keys()].find((other) => !keep.includes(other))
      if (old === undefined) return undefined
      place = this.places.get(old) ?? 0
      this.places.delete(old)
    }
    this.places.set(name, place)
    return place
  }
}
