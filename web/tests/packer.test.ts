import { describe, expect, it } from 'vitest'
import { split } from '../src/packer'

/** Walks through a file with two maps of `height` rows, in strips, and notes where every row ends up. */
function walk(height: number, rows: number): string[] {
  const seen: string[] = []
  for (let top = 0; top < 2 * height; top += rows) {
    for (const piece of split(top, Math.min(rows, 2 * height - top), height)) {
      for (let i = 0; i < piece.rows; i++) {
        expect(top + piece.skip + i).toBe(piece.map * height + piece.row + i)
        seen.push(`${piece.map}:${piece.row + i}`)
      }
    }
  }
  return seen
}

describe('the two maps in a file', () => {
  it.each([2144, 1920, 3840])('are taken apart strip by strip, %i rows each', (height) => {
    const seen = walk(height, 256)
    expect(seen).toHaveLength(2 * height)
    expect(new Set(seen).size).toBe(2 * height)
  })

  it('come out of one strip when it holds a whole tile', () => {
    expect(split(0, 1032, 516)).toEqual([
      { map: 0, row: 0, skip: 0, rows: 516 },
      { map: 1, row: 0, skip: 516, rows: 516 },
    ])
  })

  it('share the strip that lies over the line between them', () => {
    expect(split(2048, 256, 2144)).toEqual([
      { map: 0, row: 2048, skip: 0, rows: 96 },
      { map: 1, row: 0, skip: 96, rows: 160 },
    ])
  })
})
