// NASA's pictures store light in steps of grey: light in nW/cm2/sr is 10^((grey - 0.5) / 159.3) - 1.

const PER_STEP = Math.log2(10) / 159.3
const ZERO = 0.5 * PER_STEP

export const lightOf = (grey: number): number => 2 ** (grey * PER_STEP - ZERO) - 1
export const greyOf = (light: number): number => (Math.log2(light + 1) + ZERO) / PER_STEP

/** The same for the graphics chip, where a grey of 255 is 1. Two maps at once: 2012-14 and today. */
export const LIGHT = `
vec2 lightOf(vec2 grey) { return max(exp2(grey * ${(255 * PER_STEP).toFixed(6)} - ${ZERO.toFixed(6)}) - 1.0, 0.0); }
vec2 greyOf(vec2 light) { return (log2(light + 1.0) + ${ZERO.toFixed(6)}) / ${(255 * PER_STEP).toFixed(6)}; }
`
