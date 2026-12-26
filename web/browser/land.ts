import { crc32, deflateSync } from 'node:zlib'
import { greyOf } from '../src/light'
import type { MapFile, Picture } from '../src/map'

// A made-up land for the tests. On every full degree from 9 to 36 N and from 68 to 97 E stands a town.
// Where the sum of the two numbers is even, the town was lit in 2012 already. The others came later.
// Two more stand between them: one right on the western rim of the picture of India, and one that has
// grown. A bit less than half of its light was there in 2012.

export const HARBOUR = { lat: 24.5, lon: 67.5 }
export const GROWN = { lat: 21.5, lon: 79.5 }

const TOWN = 22 // nW in the middle of a town
const GREW = 0.45 // so much of the light of GROWN is old
const WIDE = 0.045 // degrees

const old = (lat: number, lon: number) => (lat + lon) % 2 === 0

function light(lat: number, lon: number, now: boolean): number {
  const lamp = (y: number, x: number) => TOWN * Math.exp(-((lat - y) ** 2 + (lon - x) ** 2) / (2 * WIDE * WIDE))
  const [y, x] = [Math.round(lat), Math.round(lon)]
  const town = y >= 9 && y <= 36 && x >= 68 && x <= 97 && (now || old(y, x))
  return (town ? lamp(y, x) : 0) + lamp(HARBOUR.lat, HARBOUR.lon) + lamp(GROWN.lat, GROWN.lon) * (now ? 1 : GREW)
}

/** Two maps one above the other, 2012-14 and today, as a PNG in shades of grey. */
function draw(west: number, north: number, perCell: number, width: number, height: number): Buffer {
  const rows = Buffer.alloc((width + 1) * height * 2)
  for (let row = 0; row < height * 2; row++) {
    const lat = north - ((row % height) + 0.5) * perCell
    for (let column = 0; column < width; column++) {
      const seen = light(lat, west + (column + 0.5) * perCell, row >= height)
      rows[row * (width + 1) + 1 + column] = Math.min(255, Math.round(greyOf(seen)))
    }
  }
  const size = Buffer.alloc(13)
  size.writeUInt32BE(width, 0)
  size.writeUInt32BE(height * 2, 4)
  size[8] = 8 // bits of grey
  const chunk = (name: string, content: Buffer) => {
    const named = Buffer.concat([Buffer.from(name), content])
    const [length, check] = [Buffer.alloc(4), Buffer.alloc(4)]
    length.writeUInt32BE(content.length)
    check.writeUInt32BE(crc32(named))
    return Buffer.concat([length, named, check])
  }
  const start = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])
  const cells = chunk('IDAT', deflateSync(rows, { level: 1 }))
  return Buffer.concat([start, chunk('IHDR', size), cells, chunk('IEND', Buffer.alloc(0))])
}

const india = { west: 67.5, north: 38.25, east: 99, south: 4.5 }
const pictures: Picture[] = [
  { name: 'around', file: 'around.webp', west: 40, north: 60, east: 125, south: -15, width: 680, height: 600 },
  { name: 'india', file: 'india.webp', ...india, width: 448, height: 480 },
  { name: 'fine', file: 'fine.webp', ...india, width: 896, height: 960 },
]
const tiles = { folder: 'tiles', size: 128, columns: 14, rows: 15, west: 67.5, north: 38.25, degrees: 2.25 }
const nights = { first: '2012-01-22', last: '2014-12-22', nights: 18 }
const map: MapFile = { made: '2026-12-26', early: nights, late: nights, pictures, tiles }

const drawn = new Map<string, Buffer>()

/** The file of the map with this name, or null. The names are those of docs/data.md. */
export function file(name: string): Buffer | null {
  if (name === 'map.json') return Buffer.from(JSON.stringify(map))
  const known = drawn.get(name)
  if (known) return known
  let made: Buffer | null = null
  const picture = pictures.find((one) => one.file === name)
  const tile = name.match(/^tiles\/(\d+)-(\d+)\.webp$/)
  if (picture) {
    const { west, north, east, width, height } = picture
    made = draw(west, north, (east - west) / width, width, height)
  } else if (tile) {
    const cell = tiles.degrees / tiles.size
    const [row, column] = [Number(tile[1]), Number(tile[2])]
    const [west, north] = [tiles.west + column * tiles.degrees, tiles.north - row * tiles.degrees]
    made = draw(west - 2 * cell, north + 2 * cell, cell, tiles.size + 4, tiles.size + 4)
  }
  if (made) drawn.set(name, made)
  return made
}
