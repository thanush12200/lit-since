// The Earth at night, seen from space. For every pixel a ray leaves the camera and meets the globe.
// There it finds latitude and longitude, and reads how much light the satellite saw in 2012-14 and
// today. The same sums are in globe.ts. Everything is counted from the place in the middle.

uniform vec3 uScreen;   // the middle of the view in pixels, and 1 / lens
uniform vec4 uCamera;   // sin and cos of the tilt, the distance d, and d * d + 2 * d * cos
uniform vec2 uMiddle;   // sin and cos of the latitude in the middle

uniform sampler2D uAround;
uniform sampler2D uIndia;
uniform sampler2D uFine;
uniform sampler2DArray uTiles;
uniform sampler2D uSlots; // for every tile its layer, and how far it has faded in
uniform vec4 uAroundAt;   // where the middle lies in each picture, and how much of it a radian covers
uniform vec4 uIndiaAt;
uniform vec4 uGridAt;     // the same for the tiles, in cells of 480 m
uniform vec3 uGrid;       // columns and rows of tiles, cells in a tile
uniform vec2 uCells;      // cells per radian in "around" and in "india"
uniform vec4 uShares;     // how far they have faded in: around, india, fine, single lamps. 0 is never read

uniform float uNow;       // 0: the light of 2012-14, 1: the light of today
uniform bool uSparks;     // true while lamps come on one by one
uniform float uAir;
uniform vec4 uLine;       // from the line of the satellite to the middle: north, east. Its lean and direction

out vec4 result;

// Already lit in 2012: #FF8900. A strong lamp turns yellow on the way to the screen, so this amber is
// a little redder than that, and a town ends up at #FF8900.
const vec3 AMBER = vec3(1.0, 0.195, 0.0);
const vec3 AMBER_HOT = vec3(1.0, 0.42, 0.12);
// Lit since: #FFE8D3 to #FDF9FF.
const vec3 WHITE = vec3(1.0, 0.8070, 0.6514);
const vec3 WHITE_HOT = vec3(0.9823, 0.9473, 1.0);
const vec3 AIR = vec3(0.17, 0.23, 0.33);
const float SHARPER = -0.25;

float chance(vec2 cell) {
  uvec2 c = uvec2(ivec2(cell) + 65536);
  uint h = c.x * 374761393u + c.y * 668265263u;
  h = (h ^ (h >> 13u)) * 1274126177u;
  return float(h ^ (h >> 16u)) / 4294967295.0;
}

// An eye does not see how strong a light is, but how much it stands out. So a part of the
// surroundings (HAZE) is taken away from a light: villages stay apart from the haze between them.
// Towns and cities burn on top of that dust. FAR is for the whole of India on one screen, where many
// villages share a pixel.
const float HAZE = 0.8;
const float HAZE_FAR = 0.3;
const float DUST = 17.0;
const float DUST_FAR = 19.0;
const float CONTRAST = 2.4;
const float FIRE = 1.5;
const float HEART = 0.7;   // so much stronger burns the middle of a large city
const float SILVER = 0.35; // how cool the white of a single village is
const float TOE = 0.006;   // less than this is black
const float TOE_FAR = 0.02;
const float NEAR = -2.5;   // cells per pixel, as a power of 2
const float FAR = 1.5;

// Light that is scattered in the air: a halo around each town, and a wide dome over a city.
const float HALO = 2.2;
const float DOME = 0.9;
const float GLOWS = 2.5; // nW. Fainter light has no halo

// How far a cell is on its way from 2012-14 to today. A finger on the line of time moves all cells
// together. In the opening every spot of 8 km has a moment of its own. A map with the year in which
// each cell came on would be read here too, and decide in the same way.
float moment(vec2 cell) {
  if (!uSparks) return uNow;
  float turn = clamp((uNow * 1.25 - chance(floor(cell / 16.0))) / 0.25, 0.0, 1.0);
  return turn * turn * (3.0 - 2.0 * turn);
}

// How much of today's light has to be new until a place turns from amber to white. Cities that did not
// change look up to a quarter brighter or darker in the two maps, so that much says nothing.
const float SAME = 0.25;
const float NEW = 0.85;

// The grey at that moment, and how much of its light came after 2012-14.
vec2 lit(vec2 grey, float now) {
  float all = mix(grey.r, grey.g, now);
  vec2 light = lightOf(vec2(grey.r, all));
  float share = 1.0 - light.r * smoothstep(0.25, 0.6, light.r) / max(light.g, 0.01);
  return vec2(all, smoothstep(SAME, NEW, share));
}

vec3 tint(float share, float heat) {
  return mix(mix(AMBER, AMBER_HOT, heat), mix(WHITE, WHITE_HOT, SILVER + (1.0 - SILVER) * heat), share);
}

// Under `least` there is only noise and the rest of clouds. Light fades in from there. The colour of a
// faint cell is mostly noise too, so it takes the colour of its surroundings.
vec3 shine(vec2 lamp, vec2 around, vec2 beyond, vec3 dust, float least) {
  float light = lightOf(lamp.xx).x / 38.0;
  float heat = smoothstep(0.65, 1.0, beyond.x) * smoothstep(0.75, 1.0, around.x) * smoothstep(0.6, 1.0, lamp.x);
  float fire = FIRE * pow(light, 1.6) * (1.0 + HEART * heat);
  float grain = dust.x * pow(max(lamp.x - dust.y * around.x, 0.0), CONTRAST);
  float share = mix(around.y, lamp.y, smoothstep(0.16, 0.42, lamp.x));
  return max((grain + fire) * smoothstep(least, least + 0.1, lamp.x) - dust.z, 0.0) * tint(share, heat);
}

vec3 glow(vec2 lamp, float power) {
  float light = lightOf(lamp.xx).x;
  return power * pow(max(light - GLOWS, 0.0) / 38.0, 1.5) * tint(lamp.y, 0.0);
}

void main() {
  vec2 at = (gl_FragCoord.xy - uScreen.xy) * uScreen.z;
  float a = 1.0 + dot(at, at);
  float b = uCamera.z + uCamera.y - at.y * uCamera.x;
  float under = b * b - a * uCamera.w; // over 0 where the ray meets the globe
  float t = uCamera.w / (b + sqrt(max(under, 0.0)));

  float e = t * at.x;
  float n = t * at.y * uCamera.y + (t - uCamera.z) * uCamera.x;
  float u = 1.0 + (uCamera.z - t) * uCamera.y + t * at.y * uCamera.x;
  float x = u * uMiddle.y - n * uMiddle.x;
  float ring = sqrt(x * x + e * e); // cos of the latitude
  float south = -asin(clamp(n - uMiddle.x * e * e / (ring + x), -1.0, 1.0));
  vec2 away = vec2(atan(e, x), south); // radians to the east and to the south of the middle
  float pixel = t * sqrt(a) * uScreen.z; // radians that a pixel covers

  // One picture lies over the other, the finer over the coarser, with soft edges.
  vec2 inAround = uAroundAt.xy + away * uAroundAt.zw;
  vec2 inIndia = uIndiaAt.xy + away * uIndiaAt.zw;
  vec2 cell = uGridAt.xy + away * uGridAt.zw;
  vec2 rim = min(inAround, 1.0 - inAround) / uAroundAt.zw;
  float known = smoothstep(0.0, 0.09, min(rim.x, rim.y)); // fades over 5 degrees
  rim = min(inIndia, 1.0 - inIndia) / uIndiaAt.zw;
  float inside = smoothstep(0.0, 0.0175, min(rim.x, rim.y)) * uShares.y; // over 1 degree

  vec2 grey = vec2(0.0);
  if (uShares.x > 0.0) grey = texture(uAround, inAround, SHARPER).rg * uShares.x * known;
  vec2 sharp = texture(uIndia, inIndia, SHARPER).rg;
  if (uShares.z > 0.0) sharp = mix(sharp, texture(uFine, inIndia, SHARPER).rg, uShares.z);

  float layer = 0.0;
  float ready = 0.0;
  vec2 within = vec2(0.0);
  if (uGrid.z > 0.0) {
    vec2 across = dFdx(cell);
    vec2 up = dFdy(cell);
    vec2 tile = clamp(floor(cell / uGrid.z), vec2(0.0), uGrid.xy - 1.0);
    vec2 slot = texelFetch(uSlots, ivec2(tile), 0).rg;
    within = cell - tile * uGrid.z + 2.0; // every tile has a border of two cells
    vec2 size = vec2(uGrid.z + 4.0);
    layer = floor(slot.r * 255.0 + 0.5);
    // Not where a pixel covers several cells: the tiles have no smaller copies for that.
    ready = slot.g * step(0.0001, inside) * (1.0 - smoothstep(1.3, 1.9, pixel * uGridAt.z));
    if (ready > 0.0) {
      vec2 one = textureGrad(uTiles, vec3(within / size, layer), across / size, up / size).rg;
      sharp = mix(sharp, one, ready);
    }
  }
  grey = mix(grey, sharp, inside);

  // The same pictures, smaller and softer, tell what surrounds this pixel.
  vec2 near = vec2(0.0);
  vec2 far = vec2(0.0);
  if (inside < 1.0) {
    float level = log2(pixel * uCells.x);
    near = textureLod(uAround, inAround, max(level + 2.0, 0.0)).rg * known;
    far = textureLod(uAround, inAround, max(level + 4.0, 3.0)).rg * known;
  }
  if (inside > 0.0) {
    float level = log2(pixel * uCells.y);
    near = mix(near, textureLod(uIndia, inIndia, max(level + 2.0, 1.0)).rg, inside);
    far = mix(far, textureLod(uIndia, inIndia, max(level + 4.0, 4.0)).rg, inside);
  }

  float now = moment(cell);
  float flare = uSparks ? 1.0 + 2.0 * now * (1.0 - now) : 1.0;
  vec2 around = lit(near, uNow);
  vec2 beyond = lit(far, uNow);

  float distant = smoothstep(NEAR, FAR, log2(pixel * uGridAt.z));
  vec3 dust = mix(vec3(DUST, HAZE, TOE), vec3(DUST_FAR, HAZE_FAR, TOE_FAR), distant);
  // Around India the rest of clouds lies over whole regions, up to 1.3 nW and with straight edges. Where
  // the surroundings are that faint, only what stands out from them is a light.
  dust.y = mix(0.9, dust.y, max(inside, smoothstep(0.2, 0.4, around.x)));
  float least = mix(0.176, 0.073, inside); // 0.9 nW around India, 0.3 nW in India

  vec3 sum = shine(lit(grey, now), around, beyond, dust, least);
  float single = uShares.w * ready;
  if (single > 0.0) {
    // Close up every cell is one soft round lamp. Its light is spread so that the whole stays as bright.
    vec3 lamps = vec3(0.0);
    vec2 middle = floor(within);
    for (int i = 0; i < 9; i++) {
      vec2 other = middle + vec2(i % 3 - 1, i / 3 - 1);
      vec2 off = within - other - 0.5;
      vec2 id = cell - within + other;
      off += 0.4 * vec2(chance(id) - 0.5, chance(id + 7919.0) - 0.5); // no lamp stands on a grid
      vec3 lamp = shine(lit(texelFetch(uTiles, ivec3(other, layer), 0).rg, now), around, beyond, dust, least);
      float narrow = mix(13.0, 6.0, smoothstep(0.02, 0.6, lamp.r)); // a strong lamp is a large lamp
      lamps += lamp * narrow * exp(-dot(off, off) * narrow);
    }
    sum = mix(sum, lamps / 3.14, single);
  }
  sum *= flare;
  // Light that is scattered in the air shows only where the ground itself is darker.
  sum += (glow(around, HALO) + glow(beyond, DOME)) * exp(-1.5 * sum.r);

  // The line of the satellite: what lies behind it has been seen, and is brightest right behind it.
  float ahead = (uLine.x - south + uLine.z * (uLine.y + away.x) * ring) * uLine.w;
  if (uSparks) {
    sum *= smoothstep(0.0, 0.01, ahead) * (1.0 + 2.0 * exp(-max(ahead, 0.0) * 14.0));
    sum += AIR * exp(-abs(ahead) / fwidth(ahead)) * uAir * step(uNow, 0.0);
  }
  sum *= step(0.0, under);

  // Air, as thin as a hair, where the ray only just misses the ground.
  float hair = max(b * uScreen.z / sqrt(a), 0.0006);
  float high = -0.5 * under / (a * hair);
  sum += AIR * uAir * exp(-max(high, 0.0) / 1.4) * exp(min(high, 0.0) / 0.8);

  vec3 shown = pow(1.0 - exp(-sum), vec3(1.0 / 2.2));
  // Less than one step of colour of noise, so that no bands show in the dark.
  float grain = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
  result = vec4(shown + (grain - 0.5) / 255.0, 1.0);
}
