import { LEAN, type Scene, SOUTHWARD } from './film'
import { type Program, program } from './gl'
import { EARTH, kmPerPixel, type Screen, toPlace, type View } from './globe'
import type { Layer, MapFile, Picture } from './map'
import { Packer, smooth } from './packer'
import globe from './shaders/globe.frag?raw'

const RAD = Math.PI / 180
const BORDER = 2 // extra cells on every side of a tile
/** How many sizes of each picture there are, and how many of the smaller ones keep lamps sharp. */
const SIZES: Record<Layer, [levels: number, sharp: number]> = { around: [8, 2], india: [7, 2], fine: [5, 3] }
/** Texture units. The packer works in the first one. */
const UNIT: Record<Layer | 'tiles' | 'slots', number> = { around: 2, india: 3, fine: 4, tiles: 5, slots: 6 }

/** From `first` to `last`, softly from 0 to 1. The two may stand in either order. */
const ramp = (value: number, first: number, last: number) => {
  const share = Math.min(1, Math.max(0, (value - first) / (last - first)))
  return share * share * (3 - 2 * share)
}

/** Draws the globe. It owns everything that lives on the graphics chip, and nothing else. */
export class Renderer {
  readonly gl: WebGL2RenderingContext
  readonly packer: Packer
  /** How far each picture has faded in, 0 to 1. */
  readonly shares: Record<Layer, number> = { around: 0, india: 0, fine: 0 }
  private readonly map: MapFile
  private readonly globe: Program
  private readonly tiles: WebGLTexture
  private readonly slots: Uint8Array
  private readonly pictures: Record<Layer, Picture>

  /** `layers`: how many tiles fit into the texture at the same time. */
  constructor(canvas: HTMLCanvasElement, map: MapFile, layers: number) {
    const gl = canvas.getContext('webgl2', { alpha: false, antialias: false, depth: false, stencil: false })
    if (!gl) throw new Error('no WebGL2')
    this.gl = gl
    this.map = map
    this.pictures = Object.fromEntries(map.pictures.map((picture) => [picture.name, picture])) as Record<Layer, Picture>
    this.packer = new Packer(gl)
    this.globe = program(gl, globe)

    // Until the pictures are there, a black cell stands for each of them.
    for (const layer of ['around', 'india', 'fine'] as const) {
      const black = gl.createTexture()
      gl.bindTexture(gl.TEXTURE_2D, black)
      gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RG8, 1, 1)
      this.bind(layer, black)
    }

    const size = map.tiles.size + 2 * BORDER
    this.tiles = gl.createTexture()
    gl.activeTexture(gl.TEXTURE0 + UNIT.tiles)
    gl.bindTexture(gl.TEXTURE_2D_ARRAY, this.tiles)
    gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 2, gl.RG8, size, size, layers)
    smooth(gl, gl.TEXTURE_2D_ARRAY)

    this.slots = new Uint8Array(map.tiles.columns * map.tiles.rows * 2)
    const slots = gl.createTexture()
    gl.activeTexture(gl.TEXTURE0 + UNIT.slots)
    gl.bindTexture(gl.TEXTURE_2D, slots)
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RG8, map.tiles.columns, map.tiles.rows)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST)
    gl.activeTexture(gl.TEXTURE0)
  }

  /** The name of the graphics chip, as far as the browser tells. */
  get chip(): string {
    const { gl } = this
    const told = gl.getExtension('WEBGL_debug_renderer_info')
    return String(gl.getParameter(told ? told.UNMASKED_RENDERER_WEBGL : gl.RENDERER))
  }

  async setPicture(layer: Layer, strips: AsyncIterable<ImageBitmap>, pause: () => Promise<unknown>): Promise<void> {
    const { width, height } = this.pictures[layer]
    this.bind(layer, await this.packer.picture(strips, [width, height], SIZES[layer], pause))
  }

  setTile(layer: number, source: ImageBitmap): void {
    this.packer.tile(source, this.tiles, layer)
  }

  /** Where the shader finds each tile, and how far it has faded in. */
  setSlots(tiles: Iterable<{ name: string; layer: number; share: number }>): void {
    const { gl } = this
    const { columns, rows } = this.map.tiles
    this.slots.fill(0)
    for (const { name, layer, share } of tiles) {
      const [row, column] = name.split('-').map(Number) as [number, number]
      this.slots.set([layer, Math.round(share * 255)], (row * columns + column) * 2)
    }
    gl.activeTexture(gl.TEXTURE0 + UNIT.slots)
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, columns, rows, gl.RG, gl.UNSIGNED_BYTE, this.slots)
    gl.activeTexture(gl.TEXTURE0)
  }

  /** `scale`: pixels of the canvas per CSS pixel. */
  draw(view: View, screen: Screen, scale: number, scene: Scene): void {
    const { gl } = this
    const { around, india } = this.pictures
    const { tiles } = this.map
    const at = this.globe.use()
    const lat = view.lat * RAD
    const lon = view.lon * RAD
    const d = view.distance / EARTH
    const [sin, cos] = [Math.sin(view.tilt * RAD), Math.cos(view.tilt * RAD)]
    const km = kmPerPixel(view, screen) / scale

    gl.viewport(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight)
    gl.uniform3f(at.uScreen!, screen.x * scale, gl.drawingBufferHeight - screen.y * scale, 1 / (screen.lens * scale))
    gl.uniform4f(at.uCamera!, sin, cos, d, d * d + 2 * d * cos)
    gl.uniform2f(at.uMiddle!, Math.sin(lat), Math.cos(lat))

    for (const layer of ['around', 'india', 'fine', 'tiles', 'slots'] as const) {
      gl.uniform1i(at[`u${layer[0]!.toUpperCase()}${layer.slice(1)}`]!, UNIT[layer])
    }
    for (const [place, box] of [
      [at.uAroundAt!, around],
      [at.uIndiaAt!, india],
    ] as const) {
      const [wide, high] = [box.east - box.west, box.north - box.south]
      gl.uniform4f(place, (view.lon - box.west) / wide, (box.north - view.lat) / high, 1 / (wide * RAD), 1 / (high * RAD))
    }
    const cell = tiles.degrees / tiles.size // about 480 metres
    const cells = 1 / (cell * RAD)
    gl.uniform4f(at.uGridAt!, (view.lon - tiles.west) / cell, (tiles.north - view.lat) / cell, cells, cells)
    gl.uniform3f(at.uGrid!, tiles.columns, tiles.rows, tiles.size)
    gl.uniform2f(at.uCells!, around.width / ((around.east - around.west) * RAD), india.width / ((india.east - india.west) * RAD))

    // What is not needed is not read: "around" when the whole window lies in India.
    const shares = this.shares
    const only = shares.india === 1 && this.lies(view, screen, india)
    gl.uniform4f(at.uShares!, only ? 0 : shares.around, shares.india, shares.fine, ramp((cell * RAD * EARTH) / km, 2.5, 5))

    gl.uniform1f(at.uNow!, scene.now)
    gl.uniform1i(at.uSparks!, scene.sparks ? 1 : 0)
    gl.uniform1f(at.uAir!, scene.air)
    gl.uniform4f(at.uLine!, lat - scene.line * RAD, lon - 80 * RAD, LEAN, SOUTHWARD)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
  }

  /** Whether everything in the window lies in a picture, more than a degree from its edge. */
  private lies(view: View, screen: Screen, box: Picture): boolean {
    for (const x of [0, 0.5, 1]) {
      for (const y of [0, 0.5, 1]) {
        const place = toPlace(view, screen, x * screen.width, y * screen.height)
        if (!place || place.lat > box.north - 1 || place.lat < box.south + 1) return false
        if (place.lon < box.west + 1 || place.lon > box.east - 1) return false
      }
    }
    return true
  }

  private bind(layer: Layer, texture: WebGLTexture) {
    const { gl } = this
    gl.activeTexture(gl.TEXTURE0 + UNIT[layer])
    gl.deleteTexture(gl.getParameter(gl.TEXTURE_BINDING_2D))
    gl.bindTexture(gl.TEXTURE_2D, texture)
    gl.activeTexture(gl.TEXTURE0)
  }
}
