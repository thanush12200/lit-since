import { describe, expect, it } from 'vitest'
import { type Camera, dragTo, farthest, flight, Glide, limit, nearest, viewOf, zoomAt } from '../src/camera'
import { EARTH, horizonAbove, kmPerPixel, type Screen, toPlace, toScreen } from '../src/globe'

const phone: Screen = { width: 390, height: 844, lens: 1575, x: 195, y: 422 }
const wide: Screen = { width: 1440, height: 900, lens: 1700, x: 720, y: 470 }
const start: Camera = { lat: 26, lon: 82, distance: 12469, lean: 27 }

describe('the limits', () => {
  it('end at about 40 km across', () => {
    for (const screen of [phone, wide]) {
      const camera = limit({ ...start, distance: 1 }, screen)
      const across = kmPerPixel(viewOf(camera, screen), screen) * Math.min(screen.width, screen.height)
      expect(across).toBeCloseTo(40, 6)
    }
  })

  it('end with the whole globe in the window, seen from straight above', () => {
    for (const screen of [phone, wide]) {
      const camera = limit({ ...start, distance: 1e9 }, screen)
      const view = viewOf(camera, screen)
      expect(view.tilt).toBeCloseTo(0, 6)
      const radius = horizonAbove(view, screen)
      expect(radius * 2).toBeLessThan(Math.min(screen.width, screen.height))
      expect(radius * 2).toBeGreaterThan(0.85 * Math.min(screen.width, screen.height))
    }
  })

  it('keep the middle where there are lights', () => {
    const camera = limit({ ...start, lat: -70, lon: 179 }, phone)
    expect(camera.lat).toBeGreaterThanOrEqual(-10)
    expect(camera.lon).toBeLessThanOrEqual(115)
  })

  it('leave a camera alone that is inside them', () => {
    expect(limit(start, phone)).toEqual(start)
    expect(nearest(phone)).toBeLessThan(start.distance)
    expect(farthest(phone)).toBeGreaterThan(start.distance)
  })
})

describe('the tilt', () => {
  it('stays the same on the way down and goes away on the way up', () => {
    const tilt = (distance: number) => viewOf({ ...start, distance }, phone).tilt
    expect(tilt(300)).toBe(27)
    expect(tilt(12469)).toBeCloseTo(27, 6)
    expect(tilt(30000)).toBeLessThan(27)
    expect(tilt(30000)).toBeGreaterThan(0)
  })
})

describe('zoom', () => {
  it('keeps the place under the finger', () => {
    for (const [x, y, factor] of [[300, 600, 1.5], [90, 500, 2.4], [250, 380, 0.8]] as const) {
      const before = toPlace(viewOf(start, phone), phone, x, y)!
      const after = zoomAt(start, phone, factor, x, y)
      const spot = toScreen(viewOf(after, phone), phone, before.lat, before.lon)
      expect(Math.hypot(spot.x - x, spot.y - y)).toBeLessThan(0.5)
      expect(after.distance).toBeCloseTo(start.distance / factor, 6)
    }
  })

  it('works when the finger points at space', () => {
    const after = zoomAt(start, phone, 2, 195, 20)
    expect(after.distance).toBeCloseTo(start.distance / 2, 6)
    expect(after.lat).toBeCloseTo(26, 6)
  })

  it('stops at the end and does not drift there', () => {
    const lowest = limit({ ...start, distance: 1 }, phone)
    expect(zoomAt(lowest, phone, 3, 10, 800)).toEqual(lowest)
  })
})

describe('drag', () => {
  it('keeps the place that was touched under the finger', () => {
    const touched = toPlace(viewOf(start, phone), phone, 200, 500)!
    const after = dragTo(start, phone, touched, 260, 430)
    const spot = toScreen(viewOf(after, phone), phone, touched.lat, touched.lon)
    expect(Math.hypot(spot.x - 260, spot.y - 430)).toBeLessThan(0.5)
  })

  it('never jumps, also at the edge of the globe', () => {
    let camera: Camera = { ...start, distance: farthest(phone) }
    const touched = toPlace(viewOf(camera, phone), phone, 340, 422)!
    for (let x = 340; x < 390; x += 2) {
      const next = dragTo(camera, phone, touched, x, 422)
      expect(Math.abs(next.lon - camera.lon)).toBeLessThan(12)
      expect(Number.isFinite(next.lat + next.lon)).toBe(true)
      camera = next
    }
  })
})

describe('glide', () => {
  it('goes on in the same direction and comes to rest', () => {
    const glide = new Glide()
    for (let i = 0; i <= 5; i++) glide.note({ ...start, lon: 82 - i * 0.2, lat: 26 }, i * 16)
    let camera: Camera = { ...start, lon: 81 }
    expect(glide.start(80)).toBe(true)
    let steps = 0
    for (let last = camera; steps < 400; steps++) {
      const next = glide.step(camera, phone, 16)
      if (!next) break
      expect(next.lon).toBeLessThan(last.lon)
      last = camera = next
    }
    expect(steps).toBeGreaterThan(20)
    expect(steps).toBeLessThan(200)
    expect(camera.lon).toBeLessThan(80)
    expect(camera.lon).toBeGreaterThan(72)
  })

  it('does not start when the finger rested before it left', () => {
    const glide = new Glide()
    for (let i = 0; i <= 5; i++) glide.note({ ...start, lon: 82 - i * 0.2 }, i * 16)
    expect(glide.start(400)).toBe(false)
  })
})

describe('a flight', () => {
  const town: Camera = { lat: 26.12, lon: 85.39, distance: 200, lean: 27 }

  it('begins and ends where it should', () => {
    const fly = flight(start, town, phone)
    expect(fly.at(0)).toMatchObject({ lat: 26, lon: 82 })
    expect(fly.at(0).distance).toBeCloseTo(12469, 3)
    expect(fly.at(1).lat).toBeCloseTo(26.12, 6)
    expect(fly.at(1).distance).toBeCloseTo(200, 3)
  })

  it('climbs between two towns that are far apart', () => {
    const other: Camera = { ...town, lat: 12.97, lon: 77.59 }
    const middle = flight(town, other, phone).at(0.5)
    expect(middle.distance).toBeGreaterThan(1500)
  })

  it('gets closer at an even pace when there is only down', () => {
    const above: Camera = { ...town, distance: 12469 }
    const fly = flight(above, town, phone)
    const step = Math.log(fly.at(0.25).distance / fly.at(0.5).distance)
    expect(step).toBeCloseTo(Math.log(fly.at(0.5).distance / fly.at(0.75).distance), 1)
    expect(fly.at(0.5).lat).toBeCloseTo(26.12, 6)
  })
})

it('knows how large the Earth is', () => {
  expect(EARTH).toBe(6371)
})
