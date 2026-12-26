import { type Program, program } from './gl'
import pack from './shaders/pack.frag?raw'
import smaller from './shaders/smaller.frag?raw'

/** Rows of a strip that belong to one map: from row `skip` of the strip to row `row` of the map. */
interface Piece {
  map: 0 | 1
  row: number
  skip: number
  rows: number
}

/** A file holds two maps of `height` rows, one above the other. A strip of it can hold rows of both. */
export function split(top: number, rows: number, height: number): Piece[] {
  return ([0, 1] as const).flatMap((map) => {
    const first = Math.max(top, map * height)
    const end = Math.min(top + rows, (map + 1) * height)
    return first < end ? [{ map, row: first - map * height, skip: first - top, rows: end - first }] : []
  })
}

/**
 * Makes textures from the files of the map. The two maps of a file end up in two channels, so that one
 * read gives the light of both times, with smaller copies in real light.
 */
export class Packer {
  private readonly gl: WebGL2RenderingContext
  private readonly pack: Program
  private readonly smaller: Program
  private readonly frame: WebGLFramebuffer

  constructor(gl: WebGL2RenderingContext) {
    this.gl = gl
    this.pack = program(gl, pack)
    this.smaller = program(gl, smaller)
    this.frame = gl.createFramebuffer()
    // Grey values exactly as they are in the file: no colour conversion, no alpha.
    gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE)
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false)
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false)
  }

  /**
   * Puts a file together from its strips. `levels` counts the picture and its smaller copies. The first
   * `sharp` copies keep single lamps sharp, the others are only read for the glow. `pause` is waited
   * for after every step, so that a large picture does not stop the globe.
   */
  async picture(
    strips: AsyncIterable<ImageBitmap>,
    [width, height]: [number, number],
    [levels, sharp]: [number, number],
    pause: () => Promise<unknown>,
  ): Promise<WebGLTexture> {
    const { gl } = this
    const texture = gl.createTexture()
    gl.bindTexture(gl.TEXTURE_2D, texture)
    gl.texStorage2D(gl.TEXTURE_2D, levels, gl.RG8, width, height)
    smooth(gl, gl.TEXTURE_2D)

    let top = 0
    for await (const strip of strips) {
      this.open(texture)
      this.pour(strip, top, height)
      this.done()
      top += strip.height
      strip.close()
      await pause()
    }
    for (let level = 1; level < levels; level++) {
      const [w, h] = [width >> level, height >> level]
      const small = this.shrink(texture, level - 1, [width >> (level - 1), height >> (level - 1)], [w, h], level > sharp)
      gl.bindTexture(gl.TEXTURE_2D, texture)
      gl.copyTexSubImage2D(gl.TEXTURE_2D, level, 0, 0, 0, 0, w, h)
      this.done(small)
      await pause()
    }
    return texture
  }

  /** Puts a tile into one layer of the texture `tiles`, which has two levels. */
  tile(source: ImageBitmap, tiles: WebGLTexture, layer: number): void {
    const { gl } = this
    const size = source.width
    const packed = this.canvas(size, size)
    this.pour(source, 0, size)
    gl.bindTexture(gl.TEXTURE_2D_ARRAY, tiles)
    gl.copyTexSubImage3D(gl.TEXTURE_2D_ARRAY, 0, 0, 0, layer, 0, 0, size, size)
    const small = this.shrink(packed, 0, [size, size], [size >> 1, size >> 1], false)
    gl.bindTexture(gl.TEXTURE_2D_ARRAY, tiles)
    gl.copyTexSubImage3D(gl.TEXTURE_2D_ARRAY, 1, 0, 0, layer, 0, 0, size >> 1, size >> 1)
    this.done(packed, small)
  }

  /** Draws a strip of a file, which begins at row `top`, into the open texture. */
  private pour(strip: ImageBitmap, top: number, height: number) {
    const { gl } = this
    const { width } = strip
    const grey = this.texture(gl.R8, width, strip.height)
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, width, strip.height, gl.RED, gl.UNSIGNED_BYTE, strip)
    const at = this.pack.use()
    gl.uniform1i(at.uStrip!, 0)
    for (const { map, row, skip, rows } of split(top, strip.height, height)) {
      gl.colorMask(map === 0, map === 1, false, false)
      gl.viewport(0, row, width, rows)
      gl.uniform1i(at.uSkip!, skip - row)
      gl.drawArrays(gl.TRIANGLES, 0, 3)
    }
    gl.colorMask(true, true, true, true)
    gl.deleteTexture(grey)
  }

  private shrink(large: WebGLTexture, level: number, from: number[], to: number[], soft: boolean): WebGLTexture {
    const { gl } = this
    const small = this.canvas(to[0]!, to[1]!)
    const at = this.smaller.use()
    gl.bindTexture(gl.TEXTURE_2D, large)
    gl.uniform1i(at.uLarge!, 0)
    gl.uniform1i(at.uLevel!, level)
    gl.uniform2f(at.uRatio!, from[0]! / to[0]!, from[1]! / to[1]!)
    gl.uniform1i(at.uSoft!, soft ? 1 : 0)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
    return small
  }

  /** A new texture that the next drawing goes into. */
  private canvas(width: number, height: number): WebGLTexture {
    const texture = this.texture(this.gl.RG8, width, height)
    this.open(texture)
    this.gl.viewport(0, 0, width, height)
    return texture
  }

  private open(texture: WebGLTexture) {
    const { gl } = this
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.frame)
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0)
  }

  private texture(format: number, width: number, height: number): WebGLTexture {
    const { gl } = this
    const texture = gl.createTexture()
    gl.bindTexture(gl.TEXTURE_2D, texture)
    gl.texStorage2D(gl.TEXTURE_2D, 1, format, width, height)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST)
    return texture
  }

  private done(...textures: WebGLTexture[]) {
    this.gl.bindFramebuffer(this.gl.FRAMEBUFFER, null)
    for (const texture of textures) this.gl.deleteTexture(texture)
  }
}

/** Read between the cells and between the sizes, also where the ground is seen at a slant. */
export function smooth(gl: WebGL2RenderingContext, kind: number) {
  gl.texParameteri(kind, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR)
  gl.texParameteri(kind, gl.TEXTURE_MAG_FILTER, gl.LINEAR)
  gl.texParameteri(kind, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE)
  gl.texParameteri(kind, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
  const slant = gl.getExtension('EXT_texture_filter_anisotropic')
  if (slant) gl.texParameterf(kind, slant.TEXTURE_MAX_ANISOTROPY_EXT, 4)
}
