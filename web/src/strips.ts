// Runs beside the page, as a worker: decodes pictures and cuts them into strips.
//
// WebKit does both on the thread that asks for it, and copies the whole picture for every strip. On
// the page itself the globe would stand still: 150 ms for the largest picture and 47 ms for each strip,
// on a fast computer.

/** Without a picture: the next strip of the job `id`, please. */
export interface Ask {
  id: number
  picture?: Blob
  rows?: number
  end?: true
}

/** Without a strip: there is nothing left. */
export interface Answer {
  id: number
  strip?: ImageBitmap
  error?: string
}

/** Grey values exactly as they are in the file. */
const EXACT: ImageBitmapOptions = { colorSpaceConversion: 'none', premultiplyAlpha: 'none' }
const BLOCK = 6 // strips. They are cut out of blocks, so that not every one costs a copy of the whole

const page = self as unknown as Worker
const jobs = new Map<number, AsyncGenerator<ImageBitmap>>()

async function* strips(picture: Blob, rows: number): AsyncGenerator<ImageBitmap> {
  const whole = await createImageBitmap(picture, EXACT)
  const { width, height } = whole
  try {
    if (height <= rows) {
      yield whole
      return
    }
    for (let top = 0; top < height; top += BLOCK * rows) {
      const block = await createImageBitmap(whole, 0, top, width, Math.min(BLOCK * rows, height - top), EXACT)
      for (let row = 0; row < block.height; row += rows) {
        yield await createImageBitmap(block, 0, row, width, Math.min(rows, block.height - row), EXACT)
      }
      block.close()
    }
  } finally {
    whole.close()
  }
}

page.onmessage = async ({ data: { id, picture, rows, end } }: MessageEvent<Ask>) => {
  if (picture) jobs.set(id, strips(picture, rows ?? Infinity))
  const job = jobs.get(id)
  if (!job) return
  if (end) {
    jobs.delete(id)
    await job.return(undefined)
    return
  }
  try {
    const { value: strip } = await job.next()
    page.postMessage({ id, strip } satisfies Answer, strip ? [strip] : [])
  } catch (error) {
    page.postMessage({ id, error: String(error) } satisfies Answer)
  }
}
