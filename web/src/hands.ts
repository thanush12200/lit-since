import { type Camera, dragTo, Glide, limit, viewOf, zoomAt } from './camera'
import { kmPerPixel, type Place, type Screen, toPlace } from './globe'

const TAP = 12 // pixels a finger may move and still tap
const TWICE = 320 // ms between two taps
const SOFT = 90 // ms: how quickly a step of the wheel or of a key is carried out

/** What the hands need to know about the globe, and what they may do with it. */
export interface Globe {
  camera: Camera
  readonly screen: Screen
  /** True when things should not move by themselves. */
  readonly calm: boolean
  /** Something was touched: the opening ends at once. */
  touched(): void
  /** There is something new to draw. */
  wake(): void
}

/** Fingers, mouse, wheel and keys. */
export class Hands {
  private readonly globe: Globe
  private readonly fingers = new Map<number, { x: number; y: number }>()
  private held: Place | null = null // the place under the finger
  private last = { x: 0, y: 0, spread: 0 }
  private travelled = 0
  private tapped = { time: -Infinity, x: 0, y: 0 }
  private readonly glide = new Glide()
  private gliding = false
  /** Steps that are still to be made: zoom as a logarithm, and pixels to the side. */
  private left = { zoom: 0, x: 0, y: 0, at: { x: 0, y: 0 } }

  constructor(globe: Globe, surface: HTMLElement) {
    this.globe = globe
    surface.addEventListener('pointerdown', (event) => this.down(event, surface))
    surface.addEventListener('pointermove', (event) => this.move(event))
    surface.addEventListener('pointerup', (event) => this.up(event, true))
    surface.addEventListener('pointercancel', (event) => this.up(event, false))
    surface.addEventListener('wheel', (event) => this.wheel(event), { passive: false })
    addEventListener('keydown', (event) => this.key(event))

    // Safari on a Mac tells about two fingers on the pad in its own way. On an iPhone the same events
    // only have to be stopped, or the page would grow.
    let size = 1
    surface.addEventListener('gesturestart', (event) => {
      event.preventDefault()
      size = 1
    })
    surface.addEventListener('gesturechange', (event) => {
      event.preventDefault()
      const { scale, clientX, clientY } = event as MouseEvent & { scale: number }
      if (!this.fingers.size) this.zoom(Math.log(scale / size), clientX, clientY)
      size = scale
    })
  }

  /** Carries out what is left to do. True while something moves. */
  step(ms: number): boolean {
    const { globe, left } = this
    let moved = this.fingers.size > 0
    if (this.gliding) {
      const next = this.glide.step(globe.camera, globe.screen, ms)
      if (next) globe.camera = next
      else this.gliding = false
      moved = true
    }
    if (Math.abs(left.zoom) + Math.hypot(left.x, left.y) > 0.001) {
      const share = globe.calm ? 1 : 1 - Math.exp(-ms / SOFT)
      if (left.zoom) globe.camera = zoomAt(globe.camera, globe.screen, Math.exp(left.zoom * share), left.at.x, left.at.y)
      if (left.x || left.y) this.turn(left.x * share, left.y * share)
      left.zoom *= 1 - share
      left.x *= 1 - share
      left.y *= 1 - share
      moved = true
    } else {
      left.zoom = left.x = left.y = 0
    }
    return moved
  }

  /** Stops everything that moves by itself. */
  rest(): void {
    this.gliding = false
    this.left.zoom = this.left.x = this.left.y = 0
  }

  /** Comes closer by a factor, given as a logarithm. The place at x, y stays where it is. */
  zoom(by: number, x: number, y: number): void {
    this.globe.touched()
    this.gliding = false
    this.left.zoom += by
    this.left.at = { x, y }
    this.globe.wake()
  }

  private down(event: PointerEvent, surface: HTMLElement) {
    if (event.pointerType === 'mouse' && event.button !== 0) return
    this.globe.touched()
    this.rest()
    surface.setPointerCapture(event.pointerId)
    this.fingers.set(event.pointerId, { x: event.clientX, y: event.clientY })
    if (this.fingers.size === 1) this.travelled = 0
    this.hold()
    this.globe.wake()
  }

  private move(event: PointerEvent) {
    const finger = this.fingers.get(event.pointerId)
    if (!finger) return
    this.travelled += Math.hypot(event.clientX - finger.x, event.clientY - finger.y)
    finger.x = event.clientX
    finger.y = event.clientY

    const { globe, last } = this
    const now = this.middle()
    if (now.spread && last.spread) {
      const distance = (globe.camera.distance * last.spread) / now.spread
      globe.camera = limit({ ...globe.camera, distance }, globe.screen)
    }
    if (this.held) globe.camera = dragTo(globe.camera, globe.screen, this.held, now.x, now.y)
    else this.turn(last.x - now.x, last.y - now.y)
    this.last = now
    this.glide.note(globe.camera, event.timeStamp)
    globe.wake()
  }

  private up(event: PointerEvent, ended: boolean) {
    if (!this.fingers.delete(event.pointerId)) return
    if (this.fingers.size) return this.hold()
    if (!ended) return
    if (this.travelled < TAP) return this.tap(event)
    this.gliding = !this.globe.calm && this.glide.start(event.timeStamp)
    this.globe.wake()
  }

  private tap({ clientX: x, clientY: y, timeStamp: time }: PointerEvent) {
    const { tapped } = this
    if (time - tapped.time < TWICE && Math.hypot(x - tapped.x, y - tapped.y) < 3 * TAP) {
      this.tapped = { time: -Infinity, x, y }
      this.zoom(Math.log(2.5), x, y)
    } else {
      this.tapped = { time, x, y }
    }
  }

  private wheel(event: WheelEvent) {
    event.preventDefault()
    const pixels = event.deltaY * (event.deltaMode === 1 ? 18 : event.deltaMode === 2 ? 400 : 1)
    // Two fingers on a pad arrive as a wheel with ctrl, in much smaller steps.
    const by = -Math.min(240, Math.max(-240, pixels)) * (event.ctrlKey ? 0.01 : 0.0022)
    this.zoom(by, event.clientX, event.clientY)
  }

  private key(event: KeyboardEvent) {
    if (event.altKey || event.ctrlKey || event.metaKey) return
    const { screen } = this.globe
    const step = Math.min(screen.width, screen.height) / 5
    const arrows: Record<string, [number, number]> = {
      ArrowLeft: [-step, 0],
      ArrowRight: [step, 0],
      ArrowUp: [0, -step],
      ArrowDown: [0, step],
    }
    const arrow = arrows[event.key]
    // The line of time uses the arrows itself.
    if (arrow && !(event.target instanceof HTMLInputElement)) {
      this.globe.touched()
      this.gliding = false
      this.left.x += arrow[0]
      this.left.y += arrow[1]
    } else if (event.key === '+' || event.key === '=') {
      this.zoom(Math.log(1.6), screen.x, screen.y)
    } else if (event.key === '-' || event.key === '_') {
      this.zoom(-Math.log(1.6), screen.x, screen.y)
    } else {
      return
    }
    event.preventDefault()
    this.globe.wake()
  }

  /** Remembers what lies under the fingers now. */
  private hold() {
    this.last = this.middle()
    const { camera, screen } = this.globe
    this.held = toPlace(viewOf(camera, screen), screen, this.last.x, this.last.y)
    this.glide.note(camera, performance.now())
  }

  /** The point between the fingers, and how far they are apart. */
  private middle() {
    const all = [...this.fingers.values()]
    const x = all.reduce((sum, finger) => sum + finger.x, 0) / all.length
    const y = all.reduce((sum, finger) => sum + finger.y, 0) / all.length
    const spread = all.length > 1 ? Math.hypot(all[0]!.x - all[1]!.x, all[0]!.y - all[1]!.y) : 0
    return { x, y, spread }
  }

  /** Turns the globe by pixels, when there is no place to hold on to. */
  private turn(x: number, y: number) {
    const { camera, screen } = this.globe
    const km = kmPerPixel(viewOf(camera, screen), screen)
    const lat = camera.lat - (y * km) / 111.2
    const lon = camera.lon + (x * km) / (111.2 * Math.cos((camera.lat * Math.PI) / 180))
    this.globe.camera = limit({ ...camera, lat, lon }, screen)
  }
}
