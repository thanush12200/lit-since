import type { Answer, Ask } from './strips'

interface Waiting {
  resolve: (strip?: ImageBitmap) => void
  reject: (error: Error) => void
}

/** Gives pictures to the worker in strips.ts, and gets them back decoded. */
export class Reader {
  private readonly worker = new Worker(new URL('./strips.ts', import.meta.url), { type: 'module' })
  private readonly waiting = new Map<number, Waiting>()
  private last = 0
  private broken = false

  constructor() {
    this.worker.onmessage = ({ data: { id, strip, error } }: MessageEvent<Answer>) => {
      const one = this.waiting.get(id)
      this.waiting.delete(id)
      if (error) one?.reject(new Error(error))
      else one?.resolve(strip)
    }
    this.worker.onerror = () => {
      this.broken = true
      for (const { reject } of this.waiting.values()) reject(new Error('no worker'))
      this.waiting.clear()
    }
  }

  /** The picture from top to bottom. Each strip is made only when it is asked for. */
  async *strips(picture: Blob, rows = Infinity): AsyncGenerator<ImageBitmap> {
    const id = ++this.last
    try {
      for (let strip = await this.ask({ id, picture, rows }); strip; strip = await this.ask({ id })) yield strip
    } finally {
      this.worker.postMessage({ id, end: true } satisfies Ask)
    }
  }

  async whole(picture: Blob): Promise<ImageBitmap> {
    for await (const strip of this.strips(picture)) return strip
    throw new Error('an empty picture')
  }

  end(): void {
    this.worker.terminate()
  }

  private ask(ask: Ask): Promise<ImageBitmap | undefined> {
    if (this.broken) return Promise.reject(new Error('no worker'))
    return new Promise((resolve, reject) => {
      this.waiting.set(ask.id, { resolve, reject })
      this.worker.postMessage(ask)
    })
  }
}
