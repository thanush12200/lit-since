// Takes rows of one map out of a strip of a file. The mask of the colours decides where they go:
// the light of 2012-14 to red, the light of today to green.
uniform sampler2D uStrip;
uniform int uSkip; // the row of the strip that would belong to row 0 of the map
out vec4 result;

void main() {
  result = vec4(texelFetch(uStrip, ivec2(gl_FragCoord.xy) + ivec2(0, uSkip), 0).r);
}
