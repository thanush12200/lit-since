import type { Grid } from './tiles'

/** The file map/map.json, see docs/data.md. */
export interface MapFile {
  made: string
  early: Era
  late: Era
  pictures: Picture[]
  tiles: Omit<Grid, 'empty'> & { folder: string; empty?: string[] }
}

interface Era {
  first: string
  last: string
  nights: number
}

export type Layer = 'around' | 'india' | 'fine'

export interface Picture {
  name: Layer
  file: string
  west: number
  north: number
  east: number
  south: number
  width: number
  height: number
}

export async function readMap(folder: string): Promise<MapFile> {
  return (await get(`${folder}map.json`)).json()
}

export async function readFile(url: string, signal?: AbortSignal): Promise<Blob> {
  return (await get(url, signal)).blob()
}

async function get(url: string, signal?: AbortSignal): Promise<Response> {
  const reply = await fetch(url, signal ? { signal } : undefined)
  if (!reply.ok) throw new Error(`${url}: ${reply.status}`)
  return reply
}
