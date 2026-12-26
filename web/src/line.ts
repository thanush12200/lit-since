/** The line of time at the bottom: a slider that a finger can take hold of anywhere. */
export class Line {
  private readonly input: HTMLInputElement

  /** `moved` gets 0 for 2012-14, 1 for now, and everything between. */
  constructor(root: HTMLElement, moved: (now: number) => void) {
    this.input = root.querySelector('input')!
    this.input.addEventListener('input', () => {
      this.show(Number(this.input.value))
      moved(this.now)
    })

    // An iPhone moves its own sliders only when the finger meets the small knob.
    const take = (event: PointerEvent) => {
      const { left, width } = this.input.getBoundingClientRect()
      const share = (event.clientX - left) / width
      this.show(share < 0.03 ? 0 : share > 0.97 ? 1 : share)
      moved(this.now)
    }
    // A browser takes the focus that code has set for one of the keyboard, and would draw a ring.
    for (const over of ['keydown', 'blur']) this.input.addEventListener(over, () => root.classList.remove('held'))
    root.addEventListener('pointerdown', (event) => {
      if (event.button !== 0) return
      event.preventDefault()
      root.classList.add('held')
      this.input.focus({ preventScroll: true })
      root.setPointerCapture(event.pointerId)
      take(event)
    })
    root.addEventListener('pointermove', (event) => {
      if (root.hasPointerCapture(event.pointerId)) take(event)
    })
  }

  get now(): number {
    return Number(this.input.value)
  }

  show(now: number): void {
    this.input.value = String(now)
    this.input.style.setProperty('--now', String(now))
    this.input.setAttribute('aria-valuetext', now === 0 ? '2012–14' : now === 1 ? 'now' : 'between 2012–14 and now')
  }
}
