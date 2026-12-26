import { test as base, expect, type Page } from '@playwright/test'
import { frame } from '../src/frames'
import { kmPerPixel, type Screen, toScreen, type View } from '../src/globe'
import { file } from './land'

export { expect }

/** A page with the made-up map. A test fails when the page reports an error that it does not expect. */
export const test = base.extend<{ missing: string[]; errors: string[]; land: void }>({
  /** Files of the map that the server does not have. */
  missing: [[], { option: true }],
  errors: async ({ page }, use) => {
    const errors: string[] = []
    page.on('pageerror', (error) => errors.push(error.message))
    page.on('console', (message) => {
      const text = message.text()
      if (/GL Driver Message .*Performance/.test(text)) return // a screenshot reads the picture back
      if (message.type() === 'error' || /WebGL|GL_/.test(text)) errors.push(text)
    })
    await use(errors)
    expect(errors).toEqual([])
  },
  land: [
    async ({ page, errors, missing }, use) => {
      void errors
      await page.route('**/data/map/**', (route) => {
        const name = new URL(route.request().url()).pathname.split('/data/map/')[1]!
        const body = missing.includes(name) ? null : file(name)
        return body ? route.fulfill({ body }) : route.fulfill({ status: 404 })
      })
      await use()
    },
    { auto: true },
  ],
})

/** Opens the page and waits until everything that the view needs has come. */
export async function open(page: Page, address = './'): Promise<void> {
  await page.goto(address)
  await settled(page)
}

export async function settled(page: Page): Promise<void> {
  await expect(page.locator('html')).toHaveAttribute('data-state', 'ready')
  await page.waitForTimeout(150)
  await expect(page.locator('html')).toHaveAttribute('data-busy', 'false')
  await expect(page.locator('canvas')).toHaveCSS('opacity', '1') // it covers the still picture
}

/** The mean colour of a square of 11 pixels. */
export async function colour(page: Page, x: number, y: number): Promise<[red: number, green: number, blue: number]> {
  const [wide] = await look(page, { x: x - 5, y: y - 5, width: 11, height: 11 })
  return wide!
}

/** The mean colour of a part of the window, and the brightest of it. */
export async function look(page: Page, clip: { x: number; y: number; width: number; height: number }) {
  const picture = (await page.screenshot({ clip })).toString('base64')
  return page.evaluate(async (base64) => {
    const image = new Image()
    image.src = `data:image/png;base64,${base64}`
    await image.decode()
    const canvas = new OffscreenCanvas(image.width, image.height)
    const pen = canvas.getContext('2d')!
    pen.drawImage(image, 0, 0)
    const { data } = pen.getImageData(0, 0, image.width, image.height)
    const [sum, most] = [
      [0, 0, 0],
      [0, 0, 0],
    ]
    for (let i = 0; i < data.length; i++) {
      if (i % 4 === 3) continue
      sum[i % 4]! += data[i]!
      most[i % 4] = Math.max(most[i % 4]!, data[i]!)
    }
    return [sum.map((value) => value / (data.length / 4)), most] as [[number, number, number], [number, number, number]]
  }, picture)
}

/** Where the middle of a light lies in the window: the mean place of what shines in a square around x, y. */
export async function middle(page: Page, x: number, y: number, half = 30): Promise<{ x: number; y: number }> {
  const clip = { x: Math.round(x) - half, y: Math.round(y) - half, width: 2 * half, height: 2 * half }
  const picture = (await page.screenshot({ clip })).toString('base64')
  const [right, down] = await page.evaluate(async (base64) => {
    const image = new Image()
    image.src = `data:image/png;base64,${base64}`
    await image.decode()
    const pen = new OffscreenCanvas(image.width, image.height).getContext('2d')!
    pen.drawImage(image, 0, 0)
    const { data } = pen.getImageData(0, 0, image.width, image.height)
    const sum = [0, 0, 0]
    for (let i = 0; i < data.length; i += 4) {
      const [column, row] = [(i / 4) % image.width, Math.floor(i / 4 / image.width)]
      sum[0]! += data[i]! * (column + 0.5)
      sum[1]! += data[i]! * (row + 0.5)
      sum[2]! += data[i]!
    }
    return [sum[0]! / sum[2]!, sum[1]! / sum[2]!] as const
  }, picture)
  return { x: clip.x + right, y: clip.y + down }
}

/** The view that ?at=lat,lon,across opens in a window. */
export function at(page: Page, lat: number, lon: number, across: number): { view: View; screen: Screen; address: string } {
  const { width, height } = page.viewportSize()!
  const { camera, screen } = frame('start', width, height)
  const distance = (across * screen.lens) / Math.min(width, height)
  const view = { lat, lon, distance, tilt: camera.lean }
  if (Math.abs(kmPerPixel(view, screen) - across / Math.min(width, height)) > 1e-9) throw new Error('another scale')
  return { view, screen, address: `./?at=${lat},${lon},${across}` }
}

/** Where a town of the made-up land stands in the window. */
export function spot({ view, screen }: { view: View; screen: Screen }, lat: number, lon: number): { x: number; y: number } {
  return toScreen(view, screen, lat, lon)
}
