// Takes the two still pictures that lie under the globe, from the globe itself:
//
//   npm run stills          (needs the files of the map in public/data/map)
//
// Run it again when the map, the tone of the light or the start position has changed. It also prints
// the numbers of .still in src/style.css, which lay the picture exactly under the globe in any window.
import { writeFile } from 'node:fs/promises'
import { chromium } from '@playwright/test'
import { createServer } from 'vite'

const WINDOWS = [
  { name: 'tall', width: 768, height: 1024, sharp: 1.25, rules: { 'any window': [768, 1024] } },
  { name: 'wide', width: 1440, height: 900, sharp: 1, rules: { '1/1 or wider': [900, 900], '13/10 or wider': [1440, 900] } },
]
const QUALITY = 0.5
const VIEW = 'start'

/** The formulas of frame() in src/frames.ts once more, for a browser that has not started any code yet. */
function css({ below, beside, edges, frame, CONTROLS, GAP }, width, height, still) {
  const { above, left, right, top, bottom } = edges(VIEW, width < height)
  const { lens, x, y } = frame(VIEW, still.width, still.height).screen
  const under = below(width, height)
  const [high, words] = under ? [1 - above, CONTROLS + GAP] : [0.95 - above, 0]
  const less = (pixels) => (pixels ? ` - ${pixels.toFixed(2)}px` : '')
  const part = (value) => `${value < 0 ? '+' : '-'} ${Math.abs(value).toFixed(6)} * var(--lens)`
  const vertical = (share) => `${(100 * share).toFixed(2)} * var(--high)`
  const middle = (left + right) / 2
  const sideways = [
    `--middle: 51vw ${part(middle)};`,
    `--beside: min(${beside(0)}px + min(380px, 48vw) ${part(left)}, 97vw ${part(right)});`,
    `left: calc(max(var(--middle), var(--beside)) ${part(x / lens)});`,
  ]
  return [
    `--lens: min(${(92 / (right - left)).toFixed(2)}vw, ${vertical(high / (bottom - top))}${less(words / (bottom - top))});`,
    ...(under ? [`left: calc(51vw ${part(middle + x / lens)});`] : sideways),
    `top: calc(${vertical(above + 0.78 * high)}${less(0.78 * words)} ${part(top + 0.78 * (bottom - top) + y / lens)});`,
    `width: calc(${(still.width / lens).toFixed(6)} * var(--lens));`,
  ].join('\n    ')
}

const server = await createServer({ server: { port: 0, host: '127.0.0.1' }, logLevel: 'error' })
await server.listen()
const browser = await chromium.launch({ channel: 'chromium' })
try {
  const frames = await server.ssrLoadModule('/src/frames.ts')
  for (const { name, width, height, sharp, rules } of WINDOWS) {
    const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: sharp, reducedMotion: 'reduce' })
    await page.goto(server.resolvedUrls.local[0])
    await page.waitForSelector('html[data-state=ready][data-busy=false]')
    await page.addStyleTag({ content: '.words { display: none } canvas { transition: none !important }' })
    const png = await page.screenshot()
    const webp = await page.evaluate(
      async ([base64, quality]) => {
        const picture = new Image()
        picture.src = `data:image/png;base64,${base64}`
        await picture.decode()
        const canvas = new OffscreenCanvas(picture.width, picture.height)
        canvas.getContext('2d').drawImage(picture, 0, 0)
        const blob = await canvas.convertToBlob({ type: 'image/webp', quality })
        return [...new Uint8Array(await blob.arrayBuffer())]
      },
      [png.toString('base64'), QUALITY],
    )
    await writeFile(new URL(`../src/still-${name}.webp`, import.meta.url), Uint8Array.from(webp))
    console.log(`still-${name}.webp: ${width * sharp} x ${height * sharp}, ${Math.round(webp.length / 1024)} KB`)
    for (const [rule, window] of Object.entries(rules)) {
      console.log(`  ${rule}:\n    ${css(frames, ...window, { width, height })}`)
    }
    await page.close()
  }
} finally {
  await browser.close()
  await server.close()
}
