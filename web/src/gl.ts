import { LIGHT } from './light'
import cover from './shaders/cover.vert?raw'

const HEAD = `#version 300 es
precision highp float;
precision highp int;
precision mediump sampler2D;
precision mediump sampler2DArray;
${LIGHT}`

export interface Program {
  /** Switches to this program and gives the places of its uniforms. */
  use(): Record<string, WebGLUniformLocation>
}

/** A program that colours every pixel of the picture. The phone compiles it in the background until the first use. */
export function program(gl: WebGL2RenderingContext, fragment: string): Program {
  const made = gl.createProgram()
  const shaders = [
    [gl.VERTEX_SHADER, cover],
    [gl.FRAGMENT_SHADER, HEAD + fragment],
  ].map(([kind, text]) => {
    const shader = gl.createShader(kind as number)!
    gl.shaderSource(shader, text as string)
    gl.compileShader(shader)
    gl.attachShader(made, shader)
    return shader
  })
  gl.linkProgram(made)

  let places: Record<string, WebGLUniformLocation> | undefined
  return {
    use() {
      gl.useProgram(made)
      if (places) return places
      if (!gl.getProgramParameter(made, gl.LINK_STATUS) && !gl.isContextLost()) {
        throw new Error(shaders.map((shader) => gl.getShaderInfoLog(shader)).join('\n') || 'the shaders do not link')
      }
      places = {}
      for (let i = 0; i < gl.getProgramParameter(made, gl.ACTIVE_UNIFORMS); i++) {
        const { name } = gl.getActiveUniform(made, i)!
        places[name] = gl.getUniformLocation(made, name)!
      }
      return places
    },
  }
}
