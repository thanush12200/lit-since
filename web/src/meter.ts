import { median } from './pace'

/** Shows how long the frames take. For tests on real phones: ?fps */
export class Meter {
  private readonly text = document.createElement('pre')
  private times: number[] = []
  private shown = 0

  constructor(parent: HTMLElement) {
    this.text.className = 'report'
    parent.append(this.text)
  }

  frame(ms: number, canvas: HTMLCanvasElement, scale: number, chip: string): void {
    if (!ms) return
    this.times = [...this.times.slice(-119), ms]
    this.shown += ms
    if (this.shown < 400) return
    this.shown = 0
    this.text.textContent = [
      `middle ${median(this.times).toFixed(1)} ms, slowest ${Math.max(...this.times).toFixed(1)} ms`,
      `${canvas.width} x ${canvas.height}, ${Math.round(scale * 100)}%`,
      chip,
    ].join('\n')
  }
}
