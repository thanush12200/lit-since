import type { Page } from '@playwright/test'
import { below, beside, CONTROLS, frame } from '../src/frames'
import { GROWN, HARBOUR } from './land'
import { at, colour, expect, look, middle, open, settled, spot, test } from './test'

const calm = { contextOptions: { reducedMotion: 'reduce' as const } }

for (const [width, height] of [
  [320, 568],
  [390, 844],
  [768, 1024],
  [900, 900],
  [667, 375],
  [844, 390],
  [1024, 768],
  [1440, 900],
  [1920, 1080],
] as const) {
  test.describe(`a window of ${width} x ${height}`, () => {
    test.use({ viewport: { width, height }, ...calm })

    test('shows lights, the sentence and the line of time', async ({ page }) => {
      await open(page)
      const [mean, most] = await look(page, { x: 0, y: 0, width, height })
      expect(mean[0]).toBeGreaterThan(3)
      expect(Math.min(...most)).toBeGreaterThan(200) // white lamps
      const [space] = await look(page, { x: 0, y: 0, width, height: 6 })
      expect(Math.max(...space)).toBeLessThan(3)

      for (const part of ['.amber', '.white', '.line']) {
        await expect(page.locator(part)).toBeVisible()
        const box = (await page.locator(part).boundingBox())!
        expect(box.x).toBeGreaterThanOrEqual(0)
        expect(box.x + box.width).toBeLessThanOrEqual(width)
        expect(box.y + box.height).toBeLessThanOrEqual(height)
      }
      const [sentence, line] = [await page.locator('.words p').boundingBox(), await page.locator('.line').boundingBox()]
      expect(sentence!.y + sentence!.height).toBeLessThanOrEqual(line!.y)
      expect(sentence!.y).toBeGreaterThanOrEqual(height - CONTROLS) // the globe leaves so much room for them
      if (!below(width, height)) expect(line!.x + line!.width).toBeLessThan(beside(width))
      expect(line!.height).toBeGreaterThanOrEqual(44) // for a finger
    })

    test('has the still picture exactly under the globe', async ({ page }) => {
      await open(page)
      const reference = width < height ? frame('start', 768, 1024).screen : frame('start', 1440, 900).screen
      const { screen } = frame('start', width, height)
      const scale = screen.lens / reference.lens
      const box = (await page.locator('.still').boundingBox())!
      expect(Math.abs(box.width - reference.width * scale)).toBeLessThan(0.5)
      expect(Math.abs(box.x + reference.x * scale - screen.x)).toBeLessThan(0.5)
      expect(Math.abs(box.y + reference.y * scale - screen.y)).toBeLessThan(0.5)
    })
  })
}

test.describe('the light of two times', () => {
  test.use({ viewport: { width: 390, height: 844 }, ...calm })

  test('is amber where it was lit in 2012, and white where it came later', async ({ page }) => {
    const view = at(page, 20, 80, 300)
    await open(page, view.address)
    const old = await colour(page, spot(view, 20, 80).x, spot(view, 20, 80).y)
    const late = await colour(page, spot(view, 20, 79).x, spot(view, 20, 79).y)
    const none = await colour(page, spot(view, 20.5, 80.5).x, spot(view, 20.5, 80.5).y)
    expect(old[0]).toBeGreaterThan(150)
    expect(old[2] / old[0]).toBeLessThan(0.6)
    expect(late[0]).toBeGreaterThan(150)
    expect(late[2] / late[0]).toBeGreaterThan(0.8)
    expect(Math.max(...none)).toBeLessThan(12)
  })

  test('is between the two where a town has grown', async ({ page }) => {
    const view = at(page, 21.5, 79.5, 300)
    await open(page, view.address)
    const blue = async (lat: number, lon: number) => {
      const [red, , blue] = await colour(page, spot(view, lat, lon).x, spot(view, lat, lon).y)
      expect(red).toBeGreaterThan(150)
      return blue / red
    }
    const [old, grown, late] = [await blue(21, 79), await blue(GROWN.lat, GROWN.lon), await blue(21, 80)]
    expect(grown).toBeGreaterThan(old + 0.1)
    expect(grown).toBeLessThan(late - 0.1)
  })

  test('changes with the line of time, by finger and by key', async ({ page }) => {
    const view = at(page, 20, 80, 300)
    await open(page, view.address)
    const slider = page.getByRole('slider')
    const late = spot(view, 20, 79)

    const line = (await slider.boundingBox())!
    await page.mouse.click(line.x + 2, line.y + line.height / 2)
    await expect(slider).toHaveValue('0')
    await settled(page)
    expect(Math.max(...(await colour(page, late.x, late.y)))).toBeLessThan(12)
    expect((await colour(page, spot(view, 20, 80).x, spot(view, 20, 80).y))[0]).toBeGreaterThan(150)

    await page.keyboard.press('End')
    await expect(slider).toHaveValue('1')
    await settled(page)
    expect((await colour(page, late.x, late.y))[2]).toBeGreaterThan(120)
  })

  test('stands where its town stands', async ({ page }) => {
    const view = at(page, 20, 80, 120)
    await open(page, view.address)
    await standsThere(page, spot(view, 20, 80))
  })

  test('is not smeared beyond the rim of the picture of India', async ({ page }) => {
    const view = at(page, HARBOUR.lat, HARBOUR.lon - 0.7, 150)
    await open(page, view.address)
    const { x, y } = spot(view, HARBOUR.lat, HARBOUR.lon)
    expect((await colour(page, x, y))[0]).toBeGreaterThan(40)
    const [, most] = await look(page, { x: 0, y: y - 60, width: Math.floor(x - 100), height: 120 })
    expect(Math.max(...most)).toBeLessThan(6)
  })
})

/** Close up a cell of the made-up map is 6 pixels wide. The light may lie less than half of that beside its town. */
async function standsThere(page: Page, town: { x: number; y: number }) {
  const light = await middle(page, town.x, town.y)
  expect(Math.abs(light.x - town.x)).toBeLessThan(2)
  expect(Math.abs(light.y - town.y)).toBeLessThan(2)
}

test.describe('the line of time', () => {
  test.use({ viewport: { width: 390, height: 844 }, ...calm })

  test('shows a ring for the keyboard, but not after a touch', async ({ page }) => {
    await open(page)
    const slider = page.getByRole('slider')
    const line = (await slider.boundingBox())!
    /** How bright it is 17 pixels above the middle of the knob, where nothing but the ring shines. */
    const ring = async () => {
      const knob = line.x + 12 + Number(await slider.inputValue()) * (line.width - 24)
      const [mean] = await look(page, { x: Math.round(knob) - 1, y: Math.round(line.y + line.height / 2) - 18, width: 2, height: 2 })
      return mean[0]
    }
    expect(await ring()).toBeLessThan(20)
    await page.keyboard.press('Tab')
    await expect(slider).toBeFocused()
    expect(await ring()).toBeGreaterThan(200)
    await page.mouse.click(line.x + line.width / 2, line.y + line.height / 2)
    await expect(slider).toBeFocused()
    expect(await ring()).toBeLessThan(20)
    await page.keyboard.press('ArrowLeft')
    expect(await ring()).toBeGreaterThan(200)
  })
})

test.describe('the globe', () => {
  test.use({ viewport: { width: 390, height: 844 }, ...calm })

  test('is not drawn again while it rests', async ({ page }) => {
    await page.addInitScript(() => {
      const draw = WebGL2RenderingContext.prototype.drawArrays
      Object.assign(window, { drawn: 0 })
      WebGL2RenderingContext.prototype.drawArrays = function (...how) {
        ;(window as unknown as { drawn: number }).drawn++
        return draw.apply(this, how)
      }
    })
    const drawn = () => page.evaluate(() => (window as unknown as { drawn: number }).drawn)
    await open(page)
    await page.mouse.move(195, 400)
    for (let i = 0; i < 5; i++) await page.mouse.wheel(0, -240) // close enough for the sharper picture
    await page.waitForTimeout(900)
    await settled(page)
    const before = await drawn()
    expect(before).toBeGreaterThan(2)
    await page.waitForTimeout(1000)
    expect(await drawn()).toBe(before)
  })

  test('opens as usual when the address makes no sense', async ({ page }) => {
    await open(page)
    const usual = await page.screenshot()
    for (const at of ['delhi,77,300', '20,80,-5', '20,80', '91e999,80,300']) {
      await open(page, `./?at=${at}`)
      expect((await page.screenshot()).equals(usual), at).toBe(true)
    }
  })

  test('follows a drag', async ({ page }) => {
    const view = at(page, 20, 80, 300)
    await open(page, view.address)
    const { x, y } = spot(view, 20, 80)
    await page.mouse.move(x, y)
    await page.mouse.down()
    await page.mouse.move(x + 30, y + 20, { steps: 4 })
    await page.mouse.move(x + 60, y + 40, { steps: 4 })
    await page.waitForTimeout(200)
    await page.mouse.up()
    await settled(page)
    expect((await colour(page, x + 60, y + 40))[0]).toBeGreaterThan(150)
    expect(Math.max(...(await colour(page, x, y)))).toBeLessThan(40)
  })

  test('comes closer to the place under the mouse', async ({ page }) => {
    const view = at(page, 20, 80, 300)
    await open(page, view.address)
    const kept = spot(view, 20, 81)
    const other = spot(view, 20, 80)
    await page.mouse.move(kept.x, kept.y)
    await page.mouse.wheel(0, -200)
    await page.waitForTimeout(900)
    await settled(page)
    expect((await colour(page, kept.x, kept.y))[0]).toBeGreaterThan(150)
    expect(Math.max(...(await colour(page, other.x, other.y)))).toBeLessThan(40)
  })

  test('turns with the arrows and comes closer with plus', async ({ page }) => {
    await open(page, at(page, 20, 80, 300).address)
    const all = { x: 0, y: 0, width: 390, height: 700 }
    const before = await page.screenshot({ clip: all })
    await page.keyboard.press('ArrowRight')
    await page.waitForTimeout(700)
    await settled(page)
    const turned = await page.screenshot({ clip: all })
    expect(turned.equals(before)).toBe(false)
    await page.keyboard.press('+')
    await page.waitForTimeout(700)
    await settled(page)
    expect((await page.screenshot({ clip: all })).equals(turned)).toBe(false)
  })

  test('never moves the page itself', async ({ page }) => {
    await open(page)
    await page.mouse.move(200, 400)
    await page.mouse.wheel(0, 900)
    await page.waitForTimeout(400)
    expect(await page.evaluate(() => [scrollX, scrollY, document.documentElement.scrollHeight <= innerHeight])).toEqual([0, 0, true])
  })
})

test.describe('fingers', () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, ...calm })

  test('come closer when two of them move apart', async ({ page }) => {
    const before = at(page, 20, 80, 300)
    await open(page, before.address)
    const { x, y } = spot(before, 20, 80)
    const glass = await page.context().newCDPSession(page)
    const touch = (type: 'touchStart' | 'touchMove', apart: number) =>
      glass.send('Input.dispatchTouchEvent', {
        type,
        touchPoints: [
          { x: x - apart, y, id: 0 },
          { x: x + apart, y, id: 1 },
        ],
      })
    await touch('touchStart', 40)
    for (const apart of [50, 60, 70, 80]) await touch('touchMove', apart)
    await glass.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] })
    await page.waitForTimeout(200)
    await settled(page)
    await cameCloser(page, before, at(page, 20, 80, 150))
  })

  test('come closer with a double tap', async ({ page }) => {
    const before = at(page, 20, 80, 300)
    await open(page, before.address)
    const { x, y } = spot(before, 20, 80)
    const glass = await page.context().newCDPSession(page)
    const start = Date.now() / 1000
    // The times are part of the events, so a slow computer does not make two single taps out of it.
    for (const [type, time] of [['touchStart', 0], ['touchEnd', 0.05], ['touchStart', 0.2], ['touchEnd', 0.25]] as const) {
      const touchPoints = type === 'touchStart' ? [{ x, y }] : []
      await glass.send('Input.dispatchTouchEvent', { type, touchPoints, timestamp: start + time })
    }
    await page.waitForTimeout(200)
    await settled(page)
    await cameCloser(page, before, at(page, 20, 80, 120))
  })

  /** The town in the middle has stayed, and the next one to the north has moved to its new place. */
  async function cameCloser(page: Page, before: ReturnType<typeof at>, after: ReturnType<typeof at>) {
    const red = async ({ x, y }: { x: number; y: number }) => (await colour(page, x, y))[0]
    expect(await red(spot(after, 20, 80))).toBeGreaterThan(150)
    expect(await red(spot(after, 21, 80))).toBeGreaterThan(150)
    expect(await red(spot(before, 21, 80))).toBeLessThan(40)
  }
})

test.describe('a phone that is turned', () => {
  test.use({ viewport: { width: 390, height: 844 }, ...calm })
  const lying = { width: 844, height: 390 }

  test('frames India again', async ({ page }) => {
    await open(page)
    await page.setViewportSize(lying)
    await settled(page)
    const turned = await page.screenshot()
    await open(page)
    expect((await page.screenshot()).equals(turned)).toBe(true)
  })

  test('keeps the place and the scale that somebody has chosen', async ({ page }) => {
    await open(page, at(page, 20, 80, 300).address)
    await page.setViewportSize(lying)
    await settled(page)
    const { x, y } = spot(at(page, 20, 80, 300), 20, 81)
    expect((await colour(page, x, y))[0]).toBeGreaterThan(150)
  })
})

test.describe('sharper pictures', () => {
  test.use({ viewport: { width: 390, height: 844 }, ...calm })

  test.describe('on a very sharp screen', () => {
    test.use({ viewport: { width: 740, height: 560 }, deviceScaleFactor: 3 })

    test('wait until somebody moves the globe, so that the first view stays light', async ({ page }) => {
      const asked: string[] = []
      page.on('request', (request) => asked.push(request.url()))
      const fine = () => asked.filter((url) => url.endsWith('fine.webp')).length
      await open(page)
      expect(fine()).toBe(0)
      await page.mouse.move(320, 300)
      await page.mouse.wheel(0, -100)
      await expect.poll(fine).toBe(1)
    })
  })

  test.describe('that are missing', () => {
    test.use({ missing: ['fine.webp', 'tiles/8-5.webp'] })

    test('leave the coarse one where it is', async ({ page, errors }) => {
      const view = at(page, 20, 80, 120)
      await open(page, view.address)
      expect((await colour(page, spot(view, 20, 80).x, spot(view, 20, 80).y))[0]).toBeGreaterThan(100)
      await standsThere(page, spot(view, 20, 80))
      expect(errors.every((error) => error.includes('404'))).toBe(true)
      errors.length = 0
    })
  })
})
