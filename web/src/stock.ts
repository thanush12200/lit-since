import { type Screen, toPlace, type View } from './globe'
import { type Layer, type MapFile, readFile } from './map'
import { Reader } from './reader'
import type { Renderer } from './renderer'
import { Shelf, wanted } from './tiles'

const LOADS = 6 // tiles that are fetched at the same time
const ROWS = 256 // of a large picture, for each frame of the globe
const FADE = 400 // ms until a new picture has replaced the coarse one
const GRACE = 500 // ms that the opening waits for the lights around India
/** From here on, in km per pixel of the glass, "india" is too coarse and "fine" is fetched. */
const COARSE = 1.5

interface Tile {
  layer: number
  share: number
}

/** Fetches the pictures that a view needs, and lets them fade in over the coarser ones. */
export class Stock {
  private readonly renderer: Renderer
  private readonly map: MapFile
  private readonly folder: string
  private readonly changed: () => void
  private readonly shelf: Shelf
  private readonly reader = new Reader()
  private readonly tiles = new Map<string, Tile>()
  private readonly loading = new Map<string, AbortController>()
  private readonly failed = new Set<string>()
  private readonly there = new Set<Layer>()
  private readonly asked = new Set<Layer>()
  private needed: string[] = []
  private shown = false
  private ended = false

  /** `changed` is called when there is something new to draw. */
  constructor(renderer: Renderer, map: MapFile, folder: string, layers: number, changed: () => void) {
    this.renderer = renderer
    this.map = map
    this.folder = folder
    this.changed = changed
    this.shelf = new Shelf(layers)
  }

  /** Fetches India, without which there is nothing to see, and gives the rest of the world a moment to come along. */
  async begin(): Promise<void> {
    const around = this.fetch('around').catch(() => this.failed.add('around')) // the neighbours stay dark
    await this.fetch('india')
    this.renderer.shares.india = 1
    await Promise.race([around, new Promise((late) => setTimeout(late, GRACE))])
    if (this.there.has('around')) this.renderer.shares.around = 1
    else around.then(this.changed)
    this.shown = true
  }

  /**
   * Call this when the view has changed. `ratio`: pixels of the glass per CSS pixel. `first`: nobody has
   * moved the globe yet. Then a very sharp screen gets no "fine" either, because the first view is to
   * be light, and that picture weighs more than all the rest.
   */
  ask(view: View, screen: Screen, ratio: number, first: boolean): void {
    if (!first && nearestGround(view, screen) / screen.lens / ratio < COARSE && !this.failed.has('fine')) {
      // Without "fine" the globe still works, only softer.
      this.fetch('fine').then(this.changed, () => this.failed.add('fine'))
    }
    this.needed = wanted(view, screen, { ...this.map.tiles, empty: this.map.tiles.empty ?? [] }, ratio)
    this.shelf.look(this.needed)
    for (const [name, load] of this.loading) if (!this.needed.includes(name)) load.abort()
    this.next()
  }

  /** Lets new pictures fade in. True while something still changes. */
  fade(ms: number): boolean {
    let busy = false
    const { shares } = this.renderer
    for (const layer of this.there) {
      if (shares[layer] === 1) continue
      shares[layer] = Math.min(1, shares[layer] + ms / FADE)
      busy = true
    }
    let moved = false
    for (const tile of this.tiles.values()) {
      if (tile.share === 1) continue
      tile.share = Math.min(1, tile.share + ms / FADE)
      moved = true
    }
    if (moved) this.show()
    return busy || moved
  }

  /** True while something that this view needs is still on its way. */
  get busy(): boolean {
    const { shares } = this.renderer
    const waiting = [...this.asked].some((layer) => shares[layer] < 1 && !this.failed.has(layer))
    return waiting || this.loading.size > 0 || [...this.tiles.values()].some((tile) => tile.share < 1)
  }

  end(): void {
    this.ended = true
    this.reader.end()
    for (const load of this.loading.values()) load.abort()
  }

  private async fetch(layer: Layer): Promise<void> {
    if (this.asked.has(layer)) return
    this.asked.add(layer)
    const { file } = this.map.pictures.find((picture) => picture.name === layer)!
    const picture = await readFile(this.folder + file)
    if (this.ended) return
    const pause = async () => this.shown && new Promise(requestAnimationFrame)
    await this.renderer.setPicture(layer, this.reader.strips(picture, ROWS), pause)
    this.there.add(layer)
  }

  private next(): void {
    for (const name of this.needed) {
      if (this.loading.size >= LOADS) return
      if (this.shelf.find(name) !== undefined || this.loading.has(name) || this.failed.has(name)) continue
      const load = new AbortController()
      this.loading.set(name, load)
      this.tile(name, load.signal)
        .catch(() => {
          if (!load.signal.aborted) this.failed.add(name) // the coarse picture stays
        })
        .finally(() => {
          this.loading.delete(name)
          if (!this.ended) this.next()
        })
    }
  }

  private async tile(name: string, signal: AbortSignal): Promise<void> {
    const file = await readFile(`${this.folder}${this.map.tiles.folder}/${name}.webp`, signal)
    if (this.ended || signal.aborted) return
    const source = await this.reader.whole(file)
    if (this.ended || signal.aborted) return source.close()
    const layer = this.shelf.put(name, this.needed)
    if (layer === undefined) return source.close()
    for (const [other, tile] of this.tiles) if (tile.layer === layer) this.tiles.delete(other)
    this.renderer.setTile(layer, source)
    source.close()
    this.tiles.set(name, { layer, share: 0 })
    this.show()
    this.changed()
  }

  private show() {
    this.renderer.setSlots([...this.tiles].map(([name, tile]) => ({ name, ...tile })))
  }
}

/** Distance of the camera to the nearest ground in the window, in km. */
function nearestGround(view: View, screen: Screen): number {
  let least = Infinity
  for (const x of [0, 0.5, 1]) {
    for (const y of [0.25, 0.5, 0.75, 1]) {
      least = Math.min(least, toPlace(view, screen, x * screen.width, y * screen.height)?.depth ?? Infinity)
    }
  }
  return least
}
