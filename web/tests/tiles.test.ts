import { describe, expect, it } from 'vitest'
import { type Screen, toPlace, type View } from '../src/globe'
import { type Grid, Shelf, wanted } from '../src/tiles'

const grid: Grid = { size: 512, columns: 14, rows: 15, west: 67.5, north: 38.25, degrees: 2.25, empty: [] }
const phone: Screen = { width: 390, height: 844, lens: 1575, x: 195, y: 422 }
const patna: View = { lat: 25.6, lon: 85.1, distance: 600, tilt: 27 }

const nameAt = (lat: number, lon: number) =>
  `${Math.floor((grid.north - lat) / grid.degrees)}-${Math.floor((lon - grid.west) / grid.degrees)}`

describe('the tiles of a view', () => {
  it('are none when a pixel is larger than a cell', () => {
    expect(wanted({ ...patna, distance: 12469 }, phone, grid, 3)).toEqual([])
  })

  it('start with the one in the middle', () => {
    expect(wanted(patna, phone, grid, 3)[0]).toBe(nameAt(25.6, 85.1))
  })

  it('cover every corner of the window', () => {
    for (const view of [patna, { ...patna, distance: 1500 }, { ...patna, distance: 200, tilt: 0 }]) {
      const names = wanted(view, phone, grid, 3)
      for (let x = 0; x <= 390; x += 39) {
        for (let y = 0; y <= 844; y += 42.2) {
          const place = toPlace(view, phone, x, y)!
          expect(names).toContain(nameAt(place.lat, place.lon))
        }
      }
    }
  })

  it('are only a few', () => {
    expect(wanted({ ...patna, distance: 200 }, phone, grid, 3).length).toBeLessThanOrEqual(6)
    expect(wanted({ ...patna, distance: 2200 }, phone, grid, 3).length).toBeLessThanOrEqual(48)
  })

  it('leave out the far ground of a low flight, where a pixel is larger than a cell again', () => {
    const low: View = { lat: 12, lon: 78, distance: 700, tilt: 72 }
    const screen: Screen = { ...phone, lens: 800 }
    const names = wanted(low, screen, grid, 3)
    expect(names).toContain(nameAt(12, 78))
    expect(names).not.toContain(nameAt(30, 78))
  })

  it('never ask for a tile that is empty or outside the map', () => {
    const middle = nameAt(25.6, 85.1)
    expect(wanted(patna, phone, { ...grid, empty: [middle] }, 3)).not.toContain(middle)
    expect(wanted({ ...patna, lat: 38.2, lon: 67.6 }, phone, grid, 3).every((name) => !name.includes('--'))).toBe(true)
    expect(wanted({ ...patna, lat: 45, lon: 60 }, phone, grid, 3)).toEqual([])
  })
})

describe('the shelf for tiles', () => {
  it('gives every tile its own place', () => {
    const shelf = new Shelf(3)
    expect(new Set(['a', 'b', 'c'].map((name) => shelf.put(name, ['a', 'b', 'c']))).size).toBe(3)
    expect(shelf.find('b')).toBe(1)
    expect(shelf.find('x')).toBeUndefined()
  })

  it('gives away the place that was not looked at for the longest time', () => {
    const shelf = new Shelf(2)
    shelf.put('a', ['a'])
    shelf.put('b', ['b'])
    shelf.look(['a'])
    expect(shelf.put('c', ['a', 'c'])).toBe(1)
    expect(shelf.find('b')).toBeUndefined()
    expect(shelf.find('a')).toBe(0)
  })

  it('never throws out a tile that is on the screen', () => {
    const shelf = new Shelf(2)
    shelf.put('a', ['a', 'b', 'c'])
    shelf.put('b', ['a', 'b', 'c'])
    expect(shelf.put('c', ['a', 'b', 'c'])).toBeUndefined()
    expect(shelf.find('a')).toBe(0)
  })
})
