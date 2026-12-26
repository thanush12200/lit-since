import { describe, expect, it } from 'vitest'
import { EARTH, horizonAbove, kmPerPixel, seen, toPlace, toScreen, type Screen, type View } from '../src/globe'

// An upright phone, 390 x 844, with a lens of 30 degrees from top to bottom.
const phone: Screen = { width: 390, height: 844, lens: 422 / Math.tan((15 * Math.PI) / 180), x: 195, y: 422 }
// 12,000 km above 8 N 82 E, aimed at 26 N.
const start: View = { lat: 26, lon: 82, distance: 12469, tilt: 27.07 }
const above: View = { lat: 20, lon: 80, distance: 3000, tilt: 0 }

describe('a place on the screen', () => {
  it('is in the middle when the camera looks at it', () => {
    const spot = toScreen(start, phone, 26, 82)
    expect(spot.x).toBeCloseTo(195, 6)
    expect(spot.y).toBeCloseTo(422, 6)
  })

  it('has north above and east on the right', () => {
    expect(toScreen(above, phone, 21, 80).y).toBeLessThan(422)
    expect(toScreen(above, phone, 20, 81).x).toBeGreaterThan(195)
  })

  it('is as far from the middle as its distance says', () => {
    // One degree of latitude is 111.2 km, and 3000 km away one pixel is 3000 / lens km.
    const pixels = 422 - toScreen(above, phone, 20.1, 80).y
    expect(pixels * kmPerPixel(above, phone)).toBeCloseTo((EARTH * Math.PI) / 1800, 2)
  })

  it('comes back as the same place', () => {
    for (const view of [start, above, { lat: 9, lon: 77, distance: 900, tilt: 74 }]) {
      for (const [lat, lon] of [[view.lat + 0.4, view.lon - 0.3], [view.lat + 3, view.lon + 2]] as const) {
        const spot = toScreen(view, phone, lat, lon)
        const place = toPlace(view, phone, spot.x, spot.y)
        expect(place?.lat).toBeCloseTo(lat, 9)
        expect(place?.lon).toBeCloseTo(lon, 9)
      }
    }
  })

  it('keeps its precision 160 km above a town', () => {
    const close: View = { lat: 25.6, lon: 85.1, distance: 160, tilt: 27 }
    const spot = toScreen(close, phone, 25.6001, 85.1001) // 15 m away
    const place = toPlace(close, phone, spot.x, spot.y)
    expect(place?.lat).toBeCloseTo(25.6001, 9)
    expect(place?.lon).toBeCloseTo(85.1001, 9)
  })
})

describe('the horizon', () => {
  it('is 13% from the top in the first view', () => {
    const top = phone.y - horizonAbove(start, phone)
    expect(top / phone.height).toBeCloseTo(0.13, 2)
  })

  it('separates the globe from space', () => {
    const top = phone.y - horizonAbove(start, phone)
    expect(toPlace(start, phone, 195, top + 1)).not.toBeNull()
    expect(toPlace(start, phone, 195, top - 1)).toBeNull()
  })

  it('hides the other side of the globe', () => {
    expect(seen(start, 26, 82)).toBe(true)
    expect(seen(start, -26, -98)).toBe(false)
    expect(seen(start, 60, 82)).toBe(true)
    expect(seen(start, 80, 82)).toBe(false)
  })
})

it('fits India between 5% and 97% of the width of the phone', () => {
  const west = toScreen(start, phone, 23.7, 68.1).x / phone.width
  const east = toScreen(start, phone, 28.2, 97.4).x / phone.width
  expect(west).toBeGreaterThan(0.04)
  expect(west).toBeLessThan(0.08)
  expect(east).toBeGreaterThan(0.93)
  expect(east).toBeLessThan(0.98)
})
