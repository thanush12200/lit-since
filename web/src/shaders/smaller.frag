// The same picture in half the size. Grey is not light: it becomes light before it is averaged.
uniform sampler2D uLarge;
uniform int uLevel;
uniform vec2 uRatio; // size of the large picture / size of the small one. A little over 2 for odd sizes
uniform bool uSoft;  // false: 2 x 2 cells, lamps stay sharp. true: 4 x 4 cells, round and even, for the glow
out vec4 result;

vec2 lightAt(ivec2 cell) {
  return lightOf(texelFetch(uLarge, clamp(cell, ivec2(0), textureSize(uLarge, uLevel) - 1), uLevel).rg);
}

void main() {
  vec2 middle = gl_FragCoord.xy * uRatio - 0.5;
  ivec2 cell = ivec2(floor(middle));
  vec2 rest = fract(middle);
  vec2 light = vec2(0.0);
  if (uSoft) {
    for (int y = -1; y < 3; y++) {
      for (int x = -1; x < 3; x++) {
        vec2 share = 0.5 - 0.25 * abs(vec2(x, y) - rest);
        light += share.x * share.y * lightAt(cell + ivec2(x, y));
      }
    }
  } else {
    for (int i = 0; i < 4; i++) {
      vec2 one = lightAt(cell + ivec2(i & 1, i >> 1));
      light += 0.25 * one * one; // squares, so that a single lamp does not drown in the dark around it
    }
    light = sqrt(light);
  }
  result = vec4(greyOf(light), 0.0, 1.0);
}
