import { describe, expect, it } from 'vitest'
import { viewOf } from '../src/camera'
import { below, beside, CONTROLS, frame, type Name } from '../src/frames'
import { horizonAbove, seen, toScreen } from '../src/globe'

const windows = {
  'iPhone 13': [390, 844],
  'iPhone 13 with the bars of Safari': [390, 664],
  'small Android': [360, 800],
  'very small phone': [320, 568],
  'tablet upright': [768, 1024],
  'square': [900, 900],
  'nearly square': [1000, 800],
  'laptop': [1440, 900],
  'large screen': [1920, 1080],
  'phone on its side': [844, 390],
  'small phone on its side': [667, 375],
  'tablet on its side': [1024, 768],
  'low laptop': [1280, 640],
  'very wide': [2560, 1080],
} as const

/** The west coast from Diu to the southern tip. */
const coast = [[20.7, 70.9], [19, 72.8], [15.4, 73.8], [12.9, 74.8], [9.97, 76.2], [8.07, 77.55]] as const
const ends = { west: [23.7, 68.1], east: [28.2, 97.4], south: [8.07, 77.55], north: [37.1, 74.5] } as const

function look(name: Name, width: number, height: number) {
  const { camera, screen } = frame(name, width, height)
  const view = viewOf(camera, screen)
  const at = (place: readonly [number, number]) => toScreen(view, screen, ...place)
  return { view, screen, horizon: screen.y - horizonAbove(view, screen), at }
}

describe.each(Object.entries(windows))('the first view on %s', (_, [width, height]) => {
  const { at, horizon, view } = look('start', width, height)

  it('shows all of India', () => {
    for (const place of Object.values(ends)) {
      const spot = at(place)
      expect(seen(view, place[0], place[1])).toBe(true)
      expect(spot.x).toBeGreaterThan(0.03 * width)
      expect(spot.x).toBeLessThan(0.98 * width)
      expect(spot.y).toBeLessThan(height)
    }
  })

  it('shows the horizon and some space above it', () => {
    expect(horizon).toBeGreaterThan(0.04 * height)
    expect(horizon).toBeLessThan(0.16 * height)
  })

  it('does not hide the south of India behind the words', () => {
    if (below(width, height)) return expect(at(ends.south).y).toBeLessThan(height - CONTROLS)
    expect(at(ends.south).y).toBeLessThan(0.96 * height)
    for (const place of coast) {
      const spot = at(place)
      if (spot.y > height - CONTROLS) expect(spot.x).toBeGreaterThan(beside(width))
    }
  })
})

it('stands where it was planned on an upright phone', () => {
  const { at, horizon } = look('start', 390, 844)
  expect(horizon / 844).toBeCloseTo(0.13, 2)
  expect(at(ends.west).x / 390).toBeCloseTo(0.05, 2)
  expect(at(ends.east).x / 390).toBeCloseTo(0.97, 2)
  expect(at(ends.south).y / 844).toBeCloseTo(0.8, 1)
})

describe('the other views', () => {
  it('looks straight down, without the horizon', () => {
    for (const [width, height] of Object.values(windows)) {
      const { view, at, horizon } = look('down', width, height)
      expect(view.tilt).toBe(0)
      expect(horizon).toBeLessThan(0)
      for (const place of Object.values(ends)) {
        expect(at(place).x).toBeGreaterThan(0)
        expect(at(place).x).toBeLessThan(width)
        expect(at(place).y).toBeGreaterThan(0)
        expect(at(place).y).toBeLessThan(height)
      }
    }
  })

  it('flies low from the south, with the Himalaya under the horizon', () => {
    for (const [width, height] of Object.values(windows)) {
      const { view, at, horizon } = look('low', width, height)
      expect(view.tilt).toBeGreaterThan(55)
      expect(horizon).toBeGreaterThan(0.05 * height)
      expect(horizon).toBeLessThan(0.4 * height)
      expect(at(ends.south).y).toBeLessThan(height)
      const everest = at([27.99, 86.93])
      expect(seen(view, 27.99, 86.93)).toBe(true)
      expect(everest.y).toBeGreaterThan(horizon)
    }
  })
})
