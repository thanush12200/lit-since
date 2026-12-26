/** Share of the full resolution, per side. Half of it is a quarter of the pixels. */
export const STEPS = [1, 0.85, 0.7, 0.6, 0.5]

const SLOW = 23 // ms: more than this is not 60 pictures a second any more
const FRAMES = 24 // the middle value of so many frames decides
const HELPS = 0.9 // fewer pixels must save at least a tenth of the time
const TRIES = 3 // steps without any help before they are taken back

/** When the pictures come too slowly, fewer pixels are drawn. The content stays the same. */
export class Pace {
  private step = 0
  private times: number[] = []
  /** The last step that helped, and its time. */
  private best = { step: 0, ms: Infinity }
  private settled = false

  get scale(): number {
    return STEPS[this.step]!
  }

  /** Notes the time of one frame while something moves. True when the resolution has changed. */
  frame(ms: number): boolean {
    this.times.push(ms)
    if (this.settled || this.times.length < FRAMES) return false
    const middle = median(this.times)
    this.times = []

    // A screen shows a picture every 16.7 ms or not at all, so one step alone may seem to change nothing.
    if (middle < this.best.ms * HELPS) this.best = { step: this.step, ms: middle }
    if (middle <= SLOW) {
      this.best = { step: this.step, ms: Infinity }
      return false
    }
    const last = this.step === STEPS.length - 1
    if (!last && this.step - this.best.step < TRIES) {
      this.step++
      return true
    }
    // Something else is slow, or the phone saves power and draws 30 a second anyway.
    this.settled = true
    if (this.step === this.best.step) return false
    this.step = this.best.step
    return true
  }

  /** Forget half-measured times, for example after a pause. */
  rest(): void {
    this.times = []
  }
}

export function median(values: readonly number[]): number {
  const sorted = [...values].sort((a, b) => a - b)
  return sorted[sorted.length >> 1] ?? 0
}
