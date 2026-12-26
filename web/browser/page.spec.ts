import { readdirSync, readFileSync } from 'node:fs'
import { gzipSync } from 'node:zlib'
import { expect, look, open, settled, test } from './test'

const all = { x: 0, y: 0, width: 390, height: 844 }
const india = { x: 60, y: 300, width: 250, height: 300 }
test.use({ viewport: { width: 390, height: 844 } })

test('opens in the dark, and a touch ends the opening at once', async ({ page }) => {
  await page.goto('./')
  await expect(page.locator('html')).toHaveAttribute('data-state', 'film')
  const [dark] = await look(page, all)
  await page.mouse.click(200, 300)
  await expect(page.locator('html')).toHaveAttribute('data-state', 'ready')
  await settled(page)
  const [lit] = await look(page, all)
  expect(dark[0]).toBeLessThan(lit[0] / 2)
  await expect(page.getByRole('slider')).toHaveValue('1')
})

test('shows the amber lights before the white ones', async ({ page }) => {
  await page.goto('./?film=4.15')
  await page.waitForTimeout(1500)
  const [old] = await look(page, india)
  await page.goto('./?film=6.3')
  await page.waitForTimeout(1500)
  const [both] = await look(page, india)
  expect(old[0]).toBeGreaterThan(3)
  expect(old[2]).toBeLessThan(old[0] / 4)
  expect(both[2]).toBeGreaterThan(old[2] * 3)
})

test.describe('for people who want less motion', () => {
  test.use({ contextOptions: { reducedMotion: 'reduce' } })

  test('there is no opening', async ({ page }) => {
    await page.addInitScript(() => {
      const seen: string[] = []
      Object.assign(window, { seen })
      new MutationObserver(() => seen.push(document.documentElement.dataset.state ?? '')).observe(document, {
        subtree: true,
        attributeFilter: ['data-state'],
      })
    })
    await open(page)
    expect(await page.evaluate(() => (window as unknown as { seen: string[] }).seen)).toEqual(['ready'])
  })
})

test('without WebGL the still picture and the sentence stay', async ({ page, errors }) => {
  await page.addInitScript(() => {
    HTMLCanvasElement.prototype.getContext = () => null
  })
  await page.goto('./')
  await expect(page.locator('html')).toHaveAttribute('data-state', 'still')
  await page.waitForTimeout(300)
  expect((await look(page, india))[0][0]).toBeGreaterThan(8)
  await expect(page.locator('.amber')).toBeVisible()
  await expect(page.locator('.line')).toBeHidden() // there is nothing to move
  expect(errors).toEqual([expect.stringContaining('no WebGL2')])
  errors.length = 0
})

test('without any code the page is complete too', async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 390, height: 844 } })
  const page = await context.newPage()
  await page.goto('http://127.0.0.1:4173/')
  await expect(page.locator('.still')).toBeVisible()
  await expect(page.locator('.amber')).toBeVisible()
  await expect(page.locator('.line')).toBeHidden()
  await context.close()
})

test('comes back when the phone has taken the graphics chip away', async ({ page }) => {
  await page.goto('./')
  await expect(page.locator('html')).toHaveAttribute('data-state', 'film')
  await page.mouse.click(200, 300)
  await settled(page)
  const [before] = await look(page, india)
  await page.evaluate(() => {
    const lose = document.querySelector('canvas')!.getContext('webgl2')!.getExtension('WEBGL_lose_context')!
    Object.assign(window, { lose })
    lose.loseContext()
  })
  await expect(page.locator('html')).toHaveAttribute('data-state', 'still')
  expect((await look(page, india))[0][0]).toBeGreaterThan(8) // the still picture
  await page.evaluate(() => (window as unknown as { lose: { restoreContext(): void } }).lose.restoreContext())
  await settled(page)
  await page.waitForTimeout(900)
  const [after] = await look(page, india)
  expect(Math.abs(after[0] - before[0])).toBeLessThan(2)
})

test('?bench flies for 20 seconds and tells the times', async ({ page }) => {
  await page.goto('./?bench')
  await page.waitForFunction(() => '__bench' in window, undefined, { timeout: 45_000 })
  const report = await page.evaluate(() => (window as unknown as { __bench: Record<string, unknown> }).__bench)
  expect(report).toMatchObject({ window: '390 x 844', chip: expect.any(String), middle: expect.any(Number) })
  expect(report.legs).toHaveLength(4)
  await expect(page.locator('.report').last()).toContainText('"middle"')
})

test('?fps shows the times while something moves', async ({ page }) => {
  await page.goto('./?fps')
  await expect(page.locator('.report')).toContainText(/middle [\d.]+ ms, slowest [\d.]+ ms/)
  await expect(page.locator('.report')).toContainText(/\d+ x \d+, \d+%/)
})

test('the code weighs at most 40 KB zipped', () => {
  const dist = new URL('../dist/', import.meta.url)
  const code = readdirSync(new URL('assets/', dist)).filter((name) => /\.(js|css)$/.test(name))
  const files = [new URL('index.html', dist), ...code.map((name) => new URL(`assets/${name}`, dist))]
  const weight = files.reduce((sum, file) => sum + gzipSync(readFileSync(file)).length, 0)
  expect(code.length).toBeGreaterThan(1)
  expect(weight).toBeLessThan(40_000)
})
